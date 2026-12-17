"""Timeline Planner service (PHASE 3)."""

from __future__ import annotations

import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import AuditLog, Organization
from app.models.playlists import Playlist, PlaylistTrack, VisualAssignment
from app.models.projects import Asset, Project
from app.models.timeline import TimelineClip, TimelineTrack
from app.schemas.playlists import TimelineClipResponse, TimelineResponse, TimelineTrackResponse
from app.schemas.timeline import TimelineClipUpdate, TimelineTrackUpdate

VALID_MODES = {"L1", "L2", "L3", "L4"}


class TimelineServiceError(Exception):
    """Raised for invalid timeline operations."""


class TimelineTrackNotFoundError(Exception):
    """The timeline track does not exist or belongs to another project."""


class TimelineClipNotFoundError(Exception):
    """The timeline clip does not exist or belongs to another project."""


def _audit(db: Session, organization: Organization, action: str, entity_type: str, entity_id: str, details: dict | None = None) -> None:
    db.add(AuditLog(organization_id=organization.id, action=action, entity_type=entity_type, entity_id=entity_id, details=details or {}))


def _asset_name(asset: Asset) -> str:
    return asset.filename


def _ordered_tracks(playlist: Playlist, mode: str) -> list[PlaylistTrack]:
    tracks = sorted(playlist.tracks, key=lambda item: item.position)
    pinned = [track for track in tracks if track.pinned]
    rest = [track for track in tracks if not track.pinned]
    settings = playlist.settings or {}
    allow_duplicates = bool(settings.get("allowDuplicates", False))
    pin_top_three = bool(settings.get("pinTopThree", False)) or mode == "L3"
    ordered: list[PlaylistTrack] = []
    if pin_top_three:
        ordered.extend(sorted(pinned, key=lambda item: item.position)[:3])
    else:
        ordered.extend(sorted(pinned, key=lambda item: item.position))
    seed = settings.get("randomSeed")
    rng = random.Random(seed if seed is not None else 0)
    if mode in {"L4"} or bool(settings.get("shuffle", False)):
        rng.shuffle(rest)
    else:
        rest = sorted(rest, key=lambda item: item.position)
    ordered.extend(rest)
    if not allow_duplicates:
        seen: set[str] = set()
        unique: list[PlaylistTrack] = []
        for track in ordered:
            if track.asset_id in seen:
                continue
            seen.add(track.asset_id)
            unique.append(track)
        ordered = unique
    return ordered


def plan_timeline(
    db: Session,
    organization: Organization,
    project: Project,
    playlist: Playlist,
    mode_override: str | None = None,
) -> tuple[list[TimelineTrack], float]:
    mode = mode_override or playlist.mode
    if mode not in VALID_MODES:
        raise TimelineServiceError("Mode timeline tidak valid.")

    # Remove existing timeline for project.
    existing_tracks = list(db.scalars(select(TimelineTrack).where(TimelineTrack.project_id == project.id)).all())
    for track in existing_tracks:
        db.delete(track)
    db.flush()

    tracks = _ordered_tracks(playlist, mode)

    # Apply target duration using asset durations.
    target = playlist.target_duration_seconds
    if target:
        selected: list[PlaylistTrack] = []
        total = 0.0
        for track in tracks:
            asset = db.get(Asset, track.asset_id)
            duration = float(asset.duration_seconds or 0.0) if asset else 0.0
            if not selected:
                selected.append(track)
                total += duration
                continue
            if total + duration <= target + 0.5:
                selected.append(track)
                total += duration
            else:
                break
        tracks = selected if selected else tracks[:1]

    # Visual assets.
    assignments = list(db.scalars(select(VisualAssignment).where(VisualAssignment.project_id == project.id, VisualAssignment.playlist_id == playlist.id).order_by(VisualAssignment.order_index)).all())
    if assignments:
        visuals = [db.get(Asset, item.asset_id) for item in assignments]
        visuals = [asset for asset in visuals if asset is not None and asset.kind == "visual" and asset.is_valid]
    else:
        visuals = list(db.scalars(select(Asset).where(Asset.project_id == project.id, Asset.kind == "visual", Asset.is_valid == True).order_by(Asset.relative_path)).all())  # noqa: E712
    visuals = visuals or []

    rng = random.Random((playlist.settings or {}).get("randomSeed", 0))

    visual_track = TimelineTrack(project_id=project.id, playlist_id=playlist.id, kind="visual", name="Visual Utama", position=0)
    audio_track = TimelineTrack(project_id=project.id, playlist_id=playlist.id, kind="audio", name="Audio Utama", position=1)
    db.add(visual_track)
    db.add(audio_track)
    db.flush()

    start = 0.0
    clip_count = 0
    for index, playlist_track in enumerate(tracks):
        asset = db.get(Asset, playlist_track.asset_id)
        if asset is None or asset.kind != "audio":
            continue
        duration = float(asset.duration_seconds or 0.0)
        if duration <= 0:
            continue
        audio_clip = TimelineClip(
            track_id=audio_track.id,
            asset_id=asset.id,
            position=clip_count,
            start_seconds=start,
            duration_seconds=duration,
            in_point_seconds=0.0,
            source_duration_seconds=asset.duration_seconds,
            label=asset.filename,
            payload={"playlistTrackId": playlist_track.id, "pinned": playlist_track.pinned},
        )
        db.add(audio_clip)

        if visuals:
            if mode == "L1":
                visual_asset = visuals[0]
            elif mode in {"L2", "L4"}:
                visual_asset = rng.choice(visuals)
            else:
                visual_asset = visuals[index % len(visuals)]
            visual_clip = TimelineClip(
                track_id=visual_track.id,
                asset_id=visual_asset.id,
                position=clip_count,
                start_seconds=start,
                duration_seconds=duration,
                in_point_seconds=0.0,
                source_duration_seconds=visual_asset.duration_seconds,
                label=visual_asset.filename,
                payload={"mode": mode},
            )
            db.add(visual_clip)
        start += duration
        clip_count += 1

    db.flush()
    _audit(db, organization, "timeline.planned", "timeline", project.id, {"playlistId": playlist.id, "mode": mode, "clips": clip_count, "durationSeconds": start})
    db.commit()
    db.refresh(visual_track)
    db.refresh(audio_track)
    return [visual_track, audio_track], start



def get_track(db: Session, project: Project, track_id: str) -> TimelineTrack:
    track = db.get(TimelineTrack, track_id)
    if track is None or track.project_id != project.id:
        raise TimelineTrackNotFoundError(track_id)
    return track


def get_clip(db: Session, project: Project, clip_id: str) -> TimelineClip:
    clip = db.get(TimelineClip, clip_id)
    if clip is None:
        raise TimelineClipNotFoundError(clip_id)
    track = db.get(TimelineTrack, clip.track_id)
    if track is None or track.project_id != project.id:
        raise TimelineClipNotFoundError(clip_id)
    return clip


def update_track(
    db: Session,
    organization: Organization,
    project: Project,
    track: TimelineTrack,
    payload: TimelineTrackUpdate,
) -> TimelineTrack:
    changes: dict[str, object] = {}
    if payload.name is not None and payload.name != track.name:
        track.name = payload.name
        changes["name"] = track.name
    if payload.locked is not None and payload.locked != track.locked:
        track.locked = payload.locked
        changes["locked"] = track.locked
    if payload.visible is not None and payload.visible != track.visible:
        track.visible = payload.visible
        changes["visible"] = track.visible
    if changes:
        _audit(db, organization, "timeline.track.updated", "timeline_track", track.id, changes)
        db.commit()
        db.refresh(track)
    return track


def _clip_track(db: Session, clip: TimelineClip) -> TimelineTrack:
    track = db.get(TimelineTrack, clip.track_id)
    if track is None:
        raise TimelineClipNotFoundError(clip.id)
    return track


def update_clip(
    db: Session,
    organization: Organization,
    project: Project,
    clip: TimelineClip,
    payload: TimelineClipUpdate,
) -> TimelineClip:
    track = _clip_track(db, clip)
    if track.locked:
        raise TimelineServiceError("Track terkunci; buka kunci sebelum mengubah clip.")
    changes: dict[str, object] = {}
    new_start = payload.startSeconds if payload.startSeconds is not None else clip.start_seconds
    new_duration = (
        payload.durationSeconds if payload.durationSeconds is not None else clip.duration_seconds
    )
    new_in_point = (
        payload.inPointSeconds if payload.inPointSeconds is not None else clip.in_point_seconds
    )
    if new_duration <= 0:
        raise TimelineServiceError("Durasi clip harus lebih dari nol.")
    if (
        clip.source_duration_seconds is not None
        and new_in_point + new_duration > clip.source_duration_seconds + 0.05
    ):
        raise TimelineServiceError("Clip melebihi durasi sumber aset.")
    siblings = db.scalars(
        select(TimelineClip).where(
            TimelineClip.track_id == track.id, TimelineClip.id != clip.id
        )
    ).all()
    new_end = new_start + new_duration
    for sibling in siblings:
        sibling_start = float(sibling.start_seconds or 0.0)
        sibling_end = sibling_start + float(sibling.duration_seconds or 0.0)
        if new_start < sibling_end - 0.001 and sibling_start < new_end - 0.001:
            raise TimelineServiceError("Clip bertumpang tindih dengan clip lain di track yang sama.")
    if new_start != clip.start_seconds:
        clip.start_seconds = new_start
        changes["startSeconds"] = new_start
    if new_duration != clip.duration_seconds:
        clip.duration_seconds = new_duration
        changes["durationSeconds"] = new_duration
    if new_in_point != clip.in_point_seconds:
        clip.in_point_seconds = new_in_point
        changes["inPointSeconds"] = new_in_point
    if changes:
        _audit(db, organization, "timeline.clip.updated", "timeline_clip", clip.id, changes)
        db.commit()
        db.refresh(clip)
    return clip


def split_clip(
    db: Session,
    organization: Organization,
    project: Project,
    clip: TimelineClip,
    at_seconds: float,
) -> TimelineClip:
    track = _clip_track(db, clip)
    if track.locked:
        raise TimelineServiceError("Track terkunci; buka kunci sebelum memotong clip.")
    clip_end = clip.start_seconds + clip.duration_seconds
    if at_seconds <= clip.start_seconds + 0.05 or at_seconds >= clip_end - 0.05:
        raise TimelineServiceError("Titik potong harus berada di dalam clip.")
    first_duration = at_seconds - clip.start_seconds
    second_duration = clip_end - at_seconds
    siblings = list(
        db.scalars(
            select(TimelineClip)
            .where(TimelineClip.track_id == track.id, TimelineClip.position > clip.position)
            .order_by(TimelineClip.position.desc())
        ).all()
    )
    for sibling in siblings:
        sibling.position += 1
    second = TimelineClip(
        track_id=track.id,
        asset_id=clip.asset_id,
        position=clip.position + 1,
        start_seconds=at_seconds,
        duration_seconds=second_duration,
        in_point_seconds=clip.in_point_seconds + first_duration,
        source_duration_seconds=clip.source_duration_seconds,
        label=clip.label,
        payload=dict(clip.payload or {}),
    )
    clip.duration_seconds = first_duration
    db.add(second)
    db.flush()
    _audit(
        db,
        organization,
        "timeline.clip.split",
        "timeline_clip",
        clip.id,
        {"atSeconds": at_seconds, "newClipId": second.id},
    )
    db.commit()
    db.refresh(clip)
    db.refresh(second)
    return second


def delete_clip(
    db: Session,
    organization: Organization,
    project: Project,
    clip: TimelineClip,
) -> None:
    track = _clip_track(db, clip)
    if track.locked:
        raise TimelineServiceError("Track terkunci; buka kunci sebelum menghapus clip.")
    clip_id = clip.id
    track_id = clip.track_id
    db.delete(clip)
    db.flush()
    remaining = list(
        db.scalars(
            select(TimelineClip)
            .where(TimelineClip.track_id == track_id)
            .order_by(TimelineClip.position)
        ).all()
    )
    for position, item in enumerate(remaining):
        item.position = position
    _audit(db, organization, "timeline.clip.deleted", "timeline_clip", clip_id, {})
    db.commit()


def get_timeline_detail(db: Session, project: Project) -> TimelineResponse:
    tracks = list(db.scalars(select(TimelineTrack).where(TimelineTrack.project_id == project.id).order_by(TimelineTrack.position)).all())
    all_clips = list(db.scalars(select(TimelineClip).join(TimelineTrack).where(TimelineTrack.project_id == project.id)).all())
    clips_by_track: dict[str, list[TimelineClip]] = {}
    for clip in all_clips:
        clips_by_track.setdefault(clip.track_id, []).append(clip)

    total = 0.0
    response_tracks = []
    for track in tracks:
        clips = sorted(clips_by_track.get(track.id, []), key=lambda item: item.position)
        for clip in clips:
            if track.kind == "audio":
                total = max(total, clip.start_seconds + clip.duration_seconds)
        response_tracks.append(
            TimelineTrackResponse(
                id=track.id,
                kind=track.kind,
                name=track.name,
                position=track.position,
                locked=track.locked,
                visible=track.visible,
                settings=track.settings or {},
                clips=[
                    TimelineClipResponse(
                        id=clip.id,
                        trackId=clip.track_id,
                        assetId=clip.asset_id,
                        position=clip.position,
                        startSeconds=clip.start_seconds,
                        durationSeconds=clip.duration_seconds,
                        inPointSeconds=clip.in_point_seconds,
                        sourceDurationSeconds=clip.source_duration_seconds,
                        label=clip.label,
                        payload=clip.payload or {},
                    )
                    for clip in clips
                ],
            )
        )
    return TimelineResponse(
        tracks=response_tracks,
        totalDurationSeconds=total,
        clipCount=sum(len(track.clips) for track in response_tracks),
    )
