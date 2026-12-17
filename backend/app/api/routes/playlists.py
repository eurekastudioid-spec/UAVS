"""Playlist Manager and Timeline Planner endpoints (PHASE 3)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.identity import Organization
from app.models.playlists import Playlist, PlaylistTrack, VisualAssignment
from app.models.projects import Project
from app.schemas.playlists import (
    PlaylistCreate,
    PlaylistListResponse,
    PlaylistResponse,
    PlaylistTrackCreate,
    PlaylistTrackListResponse,
    PlaylistTrackResponse,
    PlaylistTrackUpdate,
    PlaylistUpdate,
    TimelinePlanRequest,
    TimelineResponse,
    VisualAssignmentCreate,
    VisualAssignmentListResponse,
    VisualAssignmentResponse,
)
from app.services import playlists as playlist_service
from app.services import projects as project_service
from app.services import timeline as timeline_service

router = APIRouter(prefix="/projects/{project_id}", tags=["playlists"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _load_project(db: Session, organization: Organization, project_id: str) -> Project:
    try:
        return project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proyek tidak ditemukan.") from exc


def _playlist_not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist tidak ditemukan.")


def _track_not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track playlist tidak ditemukan.")


def _assignment_not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visual assignment tidak ditemukan.")


def _service_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


def _asset_name(db: Session, asset_id: str) -> tuple[str, float | None]:
    from app.models.projects import Asset

    asset = db.get(Asset, asset_id)
    if asset is None:
        return "Aset tidak ditemukan", None
    return asset.filename, asset.duration_seconds


def _playlist_response(db: Session, playlist: Playlist) -> PlaylistResponse:
    tracks = playlist_service.list_tracks(db, playlist)
    total = 0.0
    for track in tracks:
        _, duration = _asset_name(db, track.asset_id)
        total += float(duration or 0.0)
    return PlaylistResponse(
        id=playlist.id,
        projectId=playlist.project_id,
        name=playlist.name,
        mode=playlist.mode,  # type: ignore[arg-type]
        targetDurationSeconds=playlist.target_duration_seconds,
        settings=playlist.settings or {},
        trackCount=len(tracks),
        totalDurationSeconds=total,
        createdAt=playlist.created_at,
        updatedAt=playlist.updated_at,
    )


def _track_response(db: Session, track: PlaylistTrack) -> PlaylistTrackResponse:
    filename, duration = _asset_name(db, track.asset_id)
    return PlaylistTrackResponse(
        id=track.id,
        playlistId=track.playlist_id,
        assetId=track.asset_id,
        filename=filename,
        durationSeconds=duration,
        position=track.position,
        pinned=track.pinned,
        settings=track.settings or {},
    )


def _assignment_response(assignment: VisualAssignment) -> VisualAssignmentResponse:
    return VisualAssignmentResponse(
        id=assignment.id,
        projectId=assignment.project_id,
        playlistId=assignment.playlist_id,
        playlistTrackId=assignment.playlist_track_id,
        assetId=assignment.asset_id,
        orderIndex=assignment.order_index,
        loopEnabled=assignment.loop_enabled,
        startSeconds=assignment.start_seconds,
        endSeconds=assignment.end_seconds,
        config=assignment.config or {},
    )


@router.get("/playlists", response_model=PlaylistListResponse, summary="Daftar playlist proyek")
def list_playlists(project_id: str, db: DbSession, organization: CurrentOrganization) -> PlaylistListResponse:
    project = _load_project(db, organization, project_id)
    playlists = playlist_service.list_playlists(db, project)
    return PlaylistListResponse(items=[_playlist_response(db, item) for item in playlists], total=len(playlists))


@router.post("/playlists", response_model=PlaylistResponse, status_code=status.HTTP_201_CREATED, summary="Buat playlist")
def create_playlist(project_id: str, payload: PlaylistCreate, db: DbSession, organization: CurrentOrganization) -> PlaylistResponse:
    project = _load_project(db, organization, project_id)
    try:
        playlist = playlist_service.create_playlist(db, organization, project, payload)
    except Exception as exc:
        raise _service_error(exc) from exc
    return _playlist_response(db, playlist)


@router.get("/playlists/{playlist_id}", response_model=PlaylistResponse, summary="Detail playlist")
def get_playlist(project_id: str, playlist_id: str, db: DbSession, organization: CurrentOrganization) -> PlaylistResponse:
    project = _load_project(db, organization, project_id)
    try:
        playlist = playlist_service.get_playlist(db, project, playlist_id)
    except playlist_service.PlaylistNotFoundError as exc:
        raise _playlist_not_found() from exc
    return _playlist_response(db, playlist)


@router.patch("/playlists/{playlist_id}", response_model=PlaylistResponse, summary="Ubah playlist")
def update_playlist(project_id: str, playlist_id: str, payload: PlaylistUpdate, db: DbSession, organization: CurrentOrganization) -> PlaylistResponse:
    project = _load_project(db, organization, project_id)
    try:
        playlist = playlist_service.get_playlist(db, project, playlist_id)
        playlist = playlist_service.update_playlist(db, organization, project, playlist, payload)
    except playlist_service.PlaylistNotFoundError as exc:
        raise _playlist_not_found() from exc
    except Exception as exc:
        raise _service_error(exc) from exc
    return _playlist_response(db, playlist)


@router.delete("/playlists/{playlist_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response, summary="Hapus playlist")
def delete_playlist(project_id: str, playlist_id: str, db: DbSession, organization: CurrentOrganization) -> None:
    project = _load_project(db, organization, project_id)
    try:
        playlist = playlist_service.get_playlist(db, project, playlist_id)
        playlist_service.delete_playlist(db, organization, project, playlist)
    except playlist_service.PlaylistNotFoundError as exc:
        raise _playlist_not_found() from exc


@router.get("/playlists/{playlist_id}/tracks", response_model=PlaylistTrackListResponse, summary="Daftar track playlist")
def list_tracks(project_id: str, playlist_id: str, db: DbSession, organization: CurrentOrganization) -> PlaylistTrackListResponse:
    project = _load_project(db, organization, project_id)
    try:
        playlist = playlist_service.get_playlist(db, project, playlist_id)
    except playlist_service.PlaylistNotFoundError as exc:
        raise _playlist_not_found() from exc
    tracks = playlist_service.list_tracks(db, playlist)
    return PlaylistTrackListResponse(items=[_track_response(db, track) for track in tracks], total=len(tracks))


@router.post("/playlists/{playlist_id}/tracks", response_model=PlaylistTrackResponse, status_code=status.HTTP_201_CREATED, summary="Tambah track playlist")
def add_track(project_id: str, playlist_id: str, payload: PlaylistTrackCreate, db: DbSession, organization: CurrentOrganization) -> PlaylistTrackResponse:
    project = _load_project(db, organization, project_id)
    try:
        playlist = playlist_service.get_playlist(db, project, playlist_id)
        track = playlist_service.add_track(db, organization, project, playlist, payload)
    except playlist_service.PlaylistNotFoundError as exc:
        raise _playlist_not_found() from exc
    except Exception as exc:
        raise _service_error(exc) from exc
    return _track_response(db, track)


@router.patch("/playlists/{playlist_id}/tracks/{track_id}", response_model=PlaylistTrackResponse, summary="Ubah track playlist")
def update_track(project_id: str, playlist_id: str, track_id: str, payload: PlaylistTrackUpdate, db: DbSession, organization: CurrentOrganization) -> PlaylistTrackResponse:
    project = _load_project(db, organization, project_id)
    try:
        playlist = playlist_service.get_playlist(db, project, playlist_id)
        track = playlist_service.get_track(db, playlist, track_id)
        track = playlist_service.update_track(db, organization, playlist, track, payload)
    except (playlist_service.PlaylistNotFoundError, playlist_service.PlaylistTrackNotFoundError) as exc:
        if isinstance(exc, playlist_service.PlaylistNotFoundError):
            raise _playlist_not_found() from exc
        raise _track_not_found() from exc
    except Exception as exc:
        raise _service_error(exc) from exc
    return _track_response(db, track)


@router.delete("/playlists/{playlist_id}/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response, summary="Hapus track playlist")
def remove_track(project_id: str, playlist_id: str, track_id: str, db: DbSession, organization: CurrentOrganization) -> None:
    project = _load_project(db, organization, project_id)
    try:
        playlist = playlist_service.get_playlist(db, project, playlist_id)
        track = playlist_service.get_track(db, playlist, track_id)
        playlist_service.remove_track(db, organization, playlist, track)
    except (playlist_service.PlaylistNotFoundError, playlist_service.PlaylistTrackNotFoundError) as exc:
        if isinstance(exc, playlist_service.PlaylistNotFoundError):
            raise _playlist_not_found() from exc
        raise _track_not_found() from exc


@router.get("/visual-assignments", response_model=VisualAssignmentListResponse, summary="Daftar visual assignment")
def list_visual_assignments(project_id: str, db: DbSession, organization: CurrentOrganization, playlist_id: str | None = None) -> VisualAssignmentListResponse:
    project = _load_project(db, organization, project_id)
    assignments = playlist_service.list_visual_assignments(db, project, playlist_id)
    return VisualAssignmentListResponse(items=[_assignment_response(item) for item in assignments], total=len(assignments))


@router.post("/visual-assignments", response_model=VisualAssignmentResponse, status_code=status.HTTP_201_CREATED, summary="Buat visual assignment")
def create_visual_assignment(project_id: str, payload: VisualAssignmentCreate, db: DbSession, organization: CurrentOrganization) -> VisualAssignmentResponse:
    project = _load_project(db, organization, project_id)
    try:
        assignment = playlist_service.create_visual_assignment(db, organization, project, payload)
    except Exception as exc:
        raise _service_error(exc) from exc
    return _assignment_response(assignment)


@router.delete("/visual-assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response, summary="Hapus visual assignment")
def delete_visual_assignment(project_id: str, assignment_id: str, db: DbSession, organization: CurrentOrganization) -> None:
    project = _load_project(db, organization, project_id)
    try:
        assignment = playlist_service.get_visual_assignment(db, project, assignment_id)
        playlist_service.delete_visual_assignment(db, organization, project, assignment)
    except playlist_service.VisualAssignmentNotFoundError as exc:
        raise _assignment_not_found() from exc


@router.post("/timeline/plan", response_model=TimelineResponse, summary="Buat timeline dari playlist")
def plan_timeline(project_id: str, payload: TimelinePlanRequest, db: DbSession, organization: CurrentOrganization) -> TimelineResponse:
    project = _load_project(db, organization, project_id)
    try:
        playlist = playlist_service.get_playlist(db, project, payload.playlistId)
        timeline_service.plan_timeline(db, organization, project, playlist, payload.mode)
    except playlist_service.PlaylistNotFoundError as exc:
        raise _playlist_not_found() from exc
    except Exception as exc:
        raise _service_error(exc) from exc
    return timeline_service.get_timeline_detail(db, project)


@router.get("/timeline", response_model=TimelineResponse, summary="Detail timeline proyek")
def get_timeline(project_id: str, db: DbSession, organization: CurrentOrganization) -> TimelineResponse:
    project = _load_project(db, organization, project_id)
    return timeline_service.get_timeline_detail(db, project)
