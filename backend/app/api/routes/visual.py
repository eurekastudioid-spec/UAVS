"""Visual Studio endpoints (PHASE 5)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.db.session import get_db
from app.models.identity import Organization
from app.models.projects import Project
from app.schemas.visual import VisualSettings
from app.services import projects as project_service
from app.services import visual as visual_service

router = APIRouter(prefix="/projects/{project_id}/visual-settings", tags=["visual"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]


def _load_project(db: Session, organization: Organization, project_id: str) -> Project:
    try:
        return project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proyek tidak ditemukan.") from exc


@router.get("", response_model=VisualSettings, summary="Ambil pengaturan visual")
def get_visual_settings(project_id: str, db: DbSession, organization: CurrentOrganization) -> VisualSettings:
    project = _load_project(db, organization, project_id)
    return visual_service.get_visual_settings(db, project)


@router.put("", response_model=VisualSettings, summary="Simpan pengaturan visual")
def save_visual_settings(
    project_id: str,
    payload: VisualSettings,
    db: DbSession,
    organization: CurrentOrganization,
) -> VisualSettings:
    project = _load_project(db, organization, project_id)
    return visual_service.save_visual_settings(db, organization, project, payload)
