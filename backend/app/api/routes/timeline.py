"""Timeline Editor endpoints (PHASE 6)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.db.session import get_db
from app.models.identity import Organization
from app.models.projects import Project
from app.schemas.playlists import TimelineResponse
from app.schemas.timeline import TimelineClipSplit, TimelineClipUpdate, TimelineTrackUpdate
from app.services import projects as project_service
from app.services import timeline as timeline_service

router = APIRouter(prefix="/projects/{project_id}/timeline", tags=["timeline"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]


def _load_project(db: Session, organization: Organization, project_id: str) -> Project:
    try:
        return project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Proyek tidak ditemukan."
        ) from exc


def _not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def _service_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.patch("/tracks/{track_id}", response_model=TimelineResponse, summary="Ubah track timeline")
def update_track(
    project_id: str,
    track_id: str,
    payload: TimelineTrackUpdate,
    db: DbSession,
    organization: CurrentOrganization,
) -> TimelineResponse:
    project = _load_project(db, organization, project_id)
    try:
        track = timeline_service.get_track(db, project, track_id)
        timeline_service.update_track(db, organization, project, track, payload)
    except timeline_service.TimelineTrackNotFoundError as exc:
        raise _not_found("Track timeline tidak ditemukan.") from exc
    except timeline_service.TimelineServiceError as exc:
        raise _service_error(exc) from exc
    return timeline_service.get_timeline_detail(db, project)


@router.patch("/clips/{clip_id}", response_model=TimelineResponse, summary="Ubah clip timeline")
def update_clip(
    project_id: str,
    clip_id: str,
    payload: TimelineClipUpdate,
    db: DbSession,
    organization: CurrentOrganization,
) -> TimelineResponse:
    project = _load_project(db, organization, project_id)
    try:
        clip = timeline_service.get_clip(db, project, clip_id)
        timeline_service.update_clip(db, organization, project, clip, payload)
    except timeline_service.TimelineClipNotFoundError as exc:
        raise _not_found("Clip timeline tidak ditemukan.") from exc
    except timeline_service.TimelineServiceError as exc:
        raise _service_error(exc) from exc
    return timeline_service.get_timeline_detail(db, project)


@router.post(
    "/clips/{clip_id}/split", response_model=TimelineResponse, summary="Potong clip timeline"
)
def split_clip(
    project_id: str,
    clip_id: str,
    payload: TimelineClipSplit,
    db: DbSession,
    organization: CurrentOrganization,
) -> TimelineResponse:
    project = _load_project(db, organization, project_id)
    try:
        clip = timeline_service.get_clip(db, project, clip_id)
        timeline_service.split_clip(db, organization, project, clip, payload.atSeconds)
    except timeline_service.TimelineClipNotFoundError as exc:
        raise _not_found("Clip timeline tidak ditemukan.") from exc
    except timeline_service.TimelineServiceError as exc:
        raise _service_error(exc) from exc
    return timeline_service.get_timeline_detail(db, project)


@router.delete("/clips/{clip_id}", response_model=TimelineResponse, summary="Hapus clip timeline")
def delete_clip(
    project_id: str,
    clip_id: str,
    db: DbSession,
    organization: CurrentOrganization,
) -> TimelineResponse:
    project = _load_project(db, organization, project_id)
    try:
        clip = timeline_service.get_clip(db, project, clip_id)
        timeline_service.delete_clip(db, organization, project, clip)
    except timeline_service.TimelineClipNotFoundError as exc:
        raise _not_found("Clip timeline tidak ditemukan.") from exc
    except timeline_service.TimelineServiceError as exc:
        raise _service_error(exc) from exc
    return timeline_service.get_timeline_detail(db, project)
