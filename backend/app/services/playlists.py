"""Playlist Manager service (PHASE 3)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.identity import AuditLog, Organization
from app.models.playlists import Playlist, PlaylistTrack, VisualAssignment
from app.models.projects import Asset, Project
from app.schemas.playlists import (
    PlaylistCreate,
    PlaylistTrackCreate,
    PlaylistTrackUpdate,
    PlaylistUpdate,
    VisualAssignmentCreate,
)

MAX_PLAYLISTS_PER_PROJECT = 50
MAX_TRACKS_PER_PLAYLIST = 500


class PlaylistServiceError(Exception):
    """Raised for invalid playlist operations."""


class PlaylistNotFoundError(Exception):
    """The playlist does not exist or belongs to another project."""


class PlaylistTrackNotFoundError(Exception):
    """The playlist track does not exist."""


class VisualAssignmentNotFoundError(Exception):
    """The visual assignment does not exist."""


def _audit(db: Session, organization: Organization, action: str, entity_type: str, entity_id: str, details: dict | None = None) -> None:
    db.add(AuditLog(organization_id=organization.id, action=action, entity_type=entity_type, entity_id=entity_id, details=details or {}))


def _get_asset(db: Session, project: Project, asset_id: str, kind: str | None = None) -> Asset:
    asset = db.get(Asset, asset_id)
    if asset is None or asset.project_id != project.id:
        raise PlaylistServiceError("Aset tidak ditemukan.")
    if kind and asset.kind != kind:
        raise PlaylistServiceError(f"Aset harus berjenis {kind}.")
    return asset


def get_playlist(db: Session, project: Project, playlist_id: str) -> Playlist:
    playlist = db.get(Playlist, playlist_id)
    if playlist is None or playlist.project_id != project.id:
        raise PlaylistNotFoundError(playlist_id)
    return playlist


def list_playlists(db: Session, project: Project) -> list[Playlist]:
    return list(db.scalars(select(Playlist).where(Playlist.project_id == project.id).order_by(Playlist.created_at)).all())


def create_playlist(db: Session, organization: Organization, project: Project, payload: PlaylistCreate) -> Playlist:
    if (db.scalar(select(func.count(Playlist.id)).where(Playlist.project_id == project.id)) or 0) >= MAX_PLAYLISTS_PER_PROJECT:
        raise PlaylistServiceError("Batas playlist proyek tercapai.")
    playlist = Playlist(
        project_id=project.id,
        name=payload.name.strip(),
        mode=payload.mode,
        target_duration_seconds=payload.targetDurationSeconds,
        settings=payload.settings.model_dump(mode="json"),
    )
    db.add(playlist)
    db.flush()
    _audit(db, organization, "playlist.created", "playlist", playlist.id, {"name": playlist.name, "mode": playlist.mode})
    db.commit()
    db.refresh(playlist)
    return playlist


def update_playlist(db: Session, organization: Organization, project: Project, playlist: Playlist, payload: PlaylistUpdate) -> Playlist:
    changes: dict[str, Any] = {}
    if payload.name is not None and payload.name.strip() != playlist.name:
        playlist.name = payload.name.strip()
        changes["name"] = playlist.name
    if payload.mode is not None and payload.mode != playlist.mode:
        playlist.mode = payload.mode
        changes["mode"] = playlist.mode
    if "targetDurationSeconds" in payload.model_fields_set:
        playlist.target_duration_seconds = payload.targetDurationSeconds
        changes["targetDurationSeconds"] = playlist.target_duration_seconds
    if payload.settings is not None:
        playlist.settings = payload.settings.model_dump(mode="json")
        changes["settings"] = "diperbarui"
    if changes:
        _audit(db, organization, "playlist.updated", "playlist", playlist.id, changes)
        db.commit()
        db.refresh(playlist)
    return playlist


def delete_playlist(db: Session, organization: Organization, project: Project, playlist: Playlist) -> None:
    playlist_id = playlist.id
    db.delete(playlist)
    _audit(db, organization, "playlist.deleted", "playlist", playlist_id, {"name": playlist.name})
    db.commit()


def _next_position(db: Session, playlist: Playlist) -> int:
    max_position = db.scalar(select(func.max(PlaylistTrack.position)).where(PlaylistTrack.playlist_id == playlist.id))
    return int(max_position or -1) + 1


def add_track(db: Session, organization: Organization, project: Project, playlist: Playlist, payload: PlaylistTrackCreate) -> PlaylistTrack:
    if (db.scalar(select(func.count(PlaylistTrack.id)).where(PlaylistTrack.playlist_id == playlist.id)) or 0) >= MAX_TRACKS_PER_PLAYLIST:
        raise PlaylistServiceError("Batas track playlist tercapai.")
    asset = _get_asset(db, project, payload.assetId, "audio")
    position = payload.position if payload.position is not None else _next_position(db, playlist)
    # Shift existing tracks at or after this position.
    existing = list(db.scalars(select(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id, PlaylistTrack.position >= position)).all())
    for track in existing:
        track.position += 1
    db.flush()
    track = PlaylistTrack(
        playlist_id=playlist.id,
        asset_id=asset.id,
        position=position,
        pinned=payload.pinned,
        settings=payload.settings,
    )
    db.add(track)
    db.flush()
    _audit(db, organization, "playlist.track.added", "playlist_track", track.id, {"assetId": asset.id, "position": position})
    db.commit()
    db.refresh(track)
    return track


def get_track(db: Session, playlist: Playlist, track_id: str) -> PlaylistTrack:
    track = db.get(PlaylistTrack, track_id)
    if track is None or track.playlist_id != playlist.id:
        raise PlaylistTrackNotFoundError(track_id)
    return track


def update_track(db: Session, organization: Organization, playlist: Playlist, track: PlaylistTrack, payload: PlaylistTrackUpdate) -> PlaylistTrack:
    changes: dict[str, Any] = {}
    if payload.position is not None and payload.position != track.position:
        old_position = track.position
        new_position = payload.position
        # Move the track out of the way first so unique position constraints cannot collide.
        track.position = -1
        db.flush()
        if new_position > old_position:
            affected = list(db.scalars(select(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id, PlaylistTrack.position > old_position, PlaylistTrack.position <= new_position)).all())
            for item in sorted(affected, key=lambda track: track.position):
                item.position -= 1
                db.flush()
        elif new_position < old_position:
            affected = list(db.scalars(select(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id, PlaylistTrack.position >= new_position, PlaylistTrack.position < old_position)).all())
            for item in sorted(affected, key=lambda track: track.position, reverse=True):
                item.position += 1
                db.flush()
        track.position = new_position
        changes["position"] = new_position
    if payload.pinned is not None and payload.pinned != track.pinned:
        track.pinned = payload.pinned
        changes["pinned"] = track.pinned
    if payload.settings is not None:
        track.settings = payload.settings
        changes["settings"] = "diperbarui"
    if changes:
        _audit(db, organization, "playlist.track.updated", "playlist_track", track.id, changes)
        db.commit()
        db.refresh(track)
    return track


def remove_track(db: Session, organization: Organization, playlist: Playlist, track: PlaylistTrack) -> None:
    track_id = track.id
    position = track.position
    db.delete(track)
    db.flush()
    affected = list(db.scalars(select(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id, PlaylistTrack.position > position)).all())
    for item in affected:
        item.position -= 1
    _audit(db, organization, "playlist.track.removed", "playlist_track", track_id, {})
    db.commit()


def list_tracks(db: Session, playlist: Playlist) -> list[PlaylistTrack]:
    return list(db.scalars(select(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id).order_by(PlaylistTrack.position)).all())


def create_visual_assignment(db: Session, organization: Organization, project: Project, payload: VisualAssignmentCreate) -> VisualAssignment:
    asset = _get_asset(db, project, payload.assetId, "visual")
    playlist = None
    if payload.playlistId:
        playlist = get_playlist(db, project, payload.playlistId)
    assignment = VisualAssignment(
        project_id=project.id,
        playlist_id=playlist.id if playlist else None,
        playlist_track_id=payload.playlistTrackId,
        asset_id=asset.id,
        order_index=payload.orderIndex,
        loop_enabled=payload.loopEnabled,
        start_seconds=payload.startSeconds,
        end_seconds=payload.endSeconds,
        config=payload.config,
    )
    db.add(assignment)
    db.flush()
    _audit(db, organization, "visual_assignment.created", "visual_assignment", assignment.id, {"assetId": asset.id})
    db.commit()
    db.refresh(assignment)
    return assignment


def list_visual_assignments(db: Session, project: Project, playlist_id: str | None = None) -> list[VisualAssignment]:
    statement = select(VisualAssignment).where(VisualAssignment.project_id == project.id)
    if playlist_id:
        statement = statement.where(VisualAssignment.playlist_id == playlist_id)
    return list(db.scalars(statement.order_by(VisualAssignment.order_index)).all())


def delete_visual_assignment(db: Session, organization: Organization, project: Project, assignment: VisualAssignment) -> None:
    assignment_id = assignment.id
    db.delete(assignment)
    _audit(db, organization, "visual_assignment.deleted", "visual_assignment", assignment_id, {})
    db.commit()


def get_visual_assignment(db: Session, project: Project, assignment_id: str) -> VisualAssignment:
    assignment = db.get(VisualAssignment, assignment_id)
    if assignment is None or assignment.project_id != project.id:
        raise VisualAssignmentNotFoundError(assignment_id)
    return assignment
