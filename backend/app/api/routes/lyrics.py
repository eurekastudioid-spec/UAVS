"""Lyrics & Karaoke endpoints (PHASE 6)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.db.session import get_db
from app.models.identity import Organization
from app.models.projects import Project
from app.schemas.lyrics import (
    LyricsCreate,
    LyricsListResponse,
    LyricsResponse,
    LyricsSegmentsReplace,
    LyricsUpdate,
)
from app.services import lyrics as lyrics_service
from app.services import projects as project_service

router = APIRouter(prefix="/projects/{project_id}/lyrics", tags=["lyrics"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]


def _load_project(db: Session, organization: Organization, project_id: str) -> Project:
    try:
        return project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Proyek tidak ditemukan."
        ) from exc


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lirik tidak ditemukan.")


def _service_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("", response_model=LyricsListResponse, summary="Daftar lirik proyek")
def list_lyrics(
    project_id: str, db: DbSession, organization: CurrentOrganization
) -> LyricsListResponse:
    project = _load_project(db, organization, project_id)
    items = lyrics_service.list_lyrics(db, project)
    return LyricsListResponse(items=items, total=len(items))


@router.post(
    "",
    response_model=LyricsResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Buat atau impor lirik",
)
def create_lyrics(
    project_id: str,
    payload: LyricsCreate,
    db: DbSession,
    organization: CurrentOrganization,
) -> LyricsResponse:
    project = _load_project(db, organization, project_id)
    try:
        return lyrics_service.create_lyrics(db, organization, project, payload)
    except lyrics_service.LyricsServiceError as exc:
        raise _service_error(exc) from exc


@router.get("/{lyrics_id}", response_model=LyricsResponse, summary="Detail lirik")
def get_lyrics(
    project_id: str, lyrics_id: str, db: DbSession, organization: CurrentOrganization
) -> LyricsResponse:
    project = _load_project(db, organization, project_id)
    try:
        return lyrics_service.get_lyrics_response(db, project, lyrics_id)
    except lyrics_service.LyricsNotFoundError as exc:
        raise _not_found() from exc


@router.patch("/{lyrics_id}", response_model=LyricsResponse, summary="Ubah metadata lirik")
def update_lyrics(
    project_id: str,
    lyrics_id: str,
    payload: LyricsUpdate,
    db: DbSession,
    organization: CurrentOrganization,
) -> LyricsResponse:
    project = _load_project(db, organization, project_id)
    try:
        lyrics = lyrics_service.get_lyrics(db, project, lyrics_id)
        return lyrics_service.update_lyrics(db, organization, project, lyrics, payload)
    except lyrics_service.LyricsNotFoundError as exc:
        raise _not_found() from exc


@router.delete(
    "/{lyrics_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Hapus lirik",
)
def delete_lyrics(
    project_id: str, lyrics_id: str, db: DbSession, organization: CurrentOrganization
) -> None:
    project = _load_project(db, organization, project_id)
    try:
        lyrics = lyrics_service.get_lyrics(db, project, lyrics_id)
        lyrics_service.delete_lyrics(db, organization, project, lyrics)
    except lyrics_service.LyricsNotFoundError as exc:
        raise _not_found() from exc


@router.put("/{lyrics_id}/segments", response_model=LyricsResponse, summary="Simpan segmen lirik")
def replace_segments(
    project_id: str,
    lyrics_id: str,
    payload: LyricsSegmentsReplace,
    db: DbSession,
    organization: CurrentOrganization,
) -> LyricsResponse:
    project = _load_project(db, organization, project_id)
    try:
        lyrics = lyrics_service.get_lyrics(db, project, lyrics_id)
        return lyrics_service.replace_segments(db, organization, project, lyrics, payload)
    except lyrics_service.LyricsNotFoundError as exc:
        raise _not_found() from exc
    except lyrics_service.LyricsServiceError as exc:
        raise _service_error(exc) from exc
