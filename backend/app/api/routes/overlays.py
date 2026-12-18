"""Logo overlay endpoints (PHASE 11)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.db.session import get_db
from app.models.identity import Organization
from app.models.projects import Project
from app.schemas.overlays import (
    OverlayCreate,
    OverlayListResponse,
    OverlayResponse,
    OverlayUpdate,
)
from app.services import overlays as overlay_service
from app.services import projects as project_service

router = APIRouter(prefix="/projects/{project_id}/overlays", tags=["overlays"])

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
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Overlay tidak ditemukan.")


@router.get("", response_model=OverlayListResponse, summary="Daftar overlay logo proyek")
def list_overlays(
    project_id: str, db: DbSession, organization: CurrentOrganization
) -> OverlayListResponse:
    project = _load_project(db, organization, project_id)
    items = overlay_service.list_overlays(db, project)
    return OverlayListResponse(items=items, total=len(items))


@router.post(
    "",
    response_model=OverlayResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tambah overlay logo",
)
def create_overlay(
    project_id: str,
    payload: OverlayCreate,
    db: DbSession,
    organization: CurrentOrganization,
) -> OverlayResponse:
    project = _load_project(db, organization, project_id)
    try:
        return overlay_service.create_overlay(db, organization, project, payload)
    except overlay_service.OverlayServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.patch("/{overlay_id}", response_model=OverlayResponse, summary="Ubah overlay logo")
def update_overlay(
    project_id: str,
    overlay_id: str,
    payload: OverlayUpdate,
    db: DbSession,
    organization: CurrentOrganization,
) -> OverlayResponse:
    project = _load_project(db, organization, project_id)
    try:
        overlay = overlay_service.get_overlay(db, project, overlay_id)
        return overlay_service.update_overlay(db, organization, project, overlay, payload)
    except overlay_service.OverlayNotFoundError as exc:
        raise _not_found() from exc
    except overlay_service.OverlayServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete(
    "/{overlay_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Hapus overlay logo",
)
def delete_overlay(
    project_id: str,
    overlay_id: str,
    db: DbSession,
    organization: CurrentOrganization,
) -> None:
    project = _load_project(db, organization, project_id)
    try:
        overlay = overlay_service.get_overlay(db, project, overlay_id)
        overlay_service.delete_overlay(db, organization, project, overlay)
    except overlay_service.OverlayNotFoundError as exc:
        raise _not_found() from exc
