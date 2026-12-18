"""Project Manager endpoints: CRUD, versioned config, history, export/import, duplicate."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.identity import Organization
from app.schemas.projects import (
    ConfigHistoryResponse,
    ConfigVersionDetail,
    ProjectConfig,
    ProjectCreate,
    ProjectDetail,
    ProjectExport,
    ProjectImportRequest,
    ProjectListResponse,
    ProjectStatus,
    ProjectSummary,
    ProjectUpdate,
)
from app.services import licenses
from app.services import projects as service

router = APIRouter(prefix="/projects", tags=["projects"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proyek tidak ditemukan.")


def _load_project(db: Session, organization: Organization, project_id: str):
    try:
        return service.get_project(db, organization, project_id)
    except service.ProjectNotFoundError as exc:
        raise _not_found() from exc


def _enforce_project_limit(db: Session, organization: Organization, settings: Settings) -> None:
    try:
        licenses.enforce_limit(db, organization, "projects", settings)
    except licenses.LicenseLimitError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("", response_model=ProjectListResponse, summary="Daftar proyek")
def list_projects(
    db: DbSession,
    organization: CurrentOrganization,
    q: Annotated[str | None, Query(max_length=200, description="Cari nama proyek.")] = None,
    status_filter: Annotated[ProjectStatus | None, Query(alias="status")] = None,
) -> ProjectListResponse:
    projects = service.list_projects(db, organization, query=q, status=status_filter)
    items = [ProjectSummary(**service._summary(db, project)) for project in projects]
    return ProjectListResponse(items=items, total=len(items))


@router.post(
    "",
    response_model=ProjectDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Buat proyek baru",
)
def create_project(
    payload: ProjectCreate,
    db: DbSession,
    organization: CurrentOrganization,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProjectDetail:
    _enforce_project_limit(db, organization, settings)
    project = service.create_project(db, organization, payload)
    return service.project_detail(db, project)


@router.post(
    "/import",
    response_model=ProjectDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Impor proyek dari dokumen ekspor",
)
def import_project(
    payload: ProjectImportRequest,
    db: DbSession,
    organization: CurrentOrganization,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProjectDetail:
    _enforce_project_limit(db, organization, settings)
    project, _renamed = service.import_project(db, organization, payload)
    return service.project_detail(db, project)


@router.get("/{project_id}", response_model=ProjectDetail, summary="Detail proyek")
def get_project(project_id: str, db: DbSession, organization: CurrentOrganization) -> ProjectDetail:
    project = _load_project(db, organization, project_id)
    return service.project_detail(db, project)


@router.patch("/{project_id}", response_model=ProjectDetail, summary="Ubah metadata proyek")
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: DbSession,
    organization: CurrentOrganization,
) -> ProjectDetail:
    project = _load_project(db, organization, project_id)
    project = service.update_project(db, organization, project, payload)
    return service.project_detail(db, project)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Hapus proyek",
)
def delete_project(
    project_id: str,
    db: DbSession,
    organization: CurrentOrganization,
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    project = _load_project(db, organization, project_id)
    service.delete_project(db, organization, project, settings.thumbnail_dir)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{project_id}/duplicate",
    response_model=ProjectDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Duplikasi proyek",
)
def duplicate_project(
    project_id: str,
    db: DbSession,
    organization: CurrentOrganization,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProjectDetail:
    project = _load_project(db, organization, project_id)
    _enforce_project_limit(db, organization, settings)
    copy = service.duplicate_project(db, organization, project)
    return service.project_detail(db, copy)


@router.put(
    "/{project_id}/config",
    response_model=ProjectDetail,
    summary="Simpan konfigurasi sebagai versi baru",
)
def save_config(
    project_id: str,
    payload: ProjectConfig,
    db: DbSession,
    organization: CurrentOrganization,
) -> ProjectDetail:
    project = _load_project(db, organization, project_id)
    project, _created = service.save_config(db, organization, project, payload)
    return service.project_detail(db, project)


@router.get(
    "/{project_id}/configs",
    response_model=ConfigHistoryResponse,
    summary="Riwayat versi konfigurasi",
)
def list_configs(
    project_id: str, db: DbSession, organization: CurrentOrganization
) -> ConfigHistoryResponse:
    project = _load_project(db, organization, project_id)
    return service.list_config_versions(db, project)


@router.get(
    "/{project_id}/configs/{version}",
    response_model=ConfigVersionDetail,
    summary="Detail satu versi konfigurasi",
)
def get_config(
    project_id: str, version: int, db: DbSession, organization: CurrentOrganization
) -> ConfigVersionDetail:
    project = _load_project(db, organization, project_id)
    try:
        return service.get_config_version(db, project, version)
    except service.ConfigVersionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Versi konfigurasi {version} tidak ditemukan.",
        ) from exc


@router.post(
    "/{project_id}/configs/{version}/restore",
    response_model=ProjectDetail,
    summary="Pulihkan versi konfigurasi sebagai versi baru",
)
def restore_config(
    project_id: str, version: int, db: DbSession, organization: CurrentOrganization
) -> ProjectDetail:
    project = _load_project(db, organization, project_id)
    try:
        project, _changed = service.restore_config_version(db, organization, project, version)
    except service.ConfigVersionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Versi konfigurasi {version} tidak ditemukan.",
        ) from exc
    return service.project_detail(db, project)


@router.get(
    "/{project_id}/export",
    response_model=ProjectExport,
    summary="Ekspor proyek sebagai dokumen JSON",
)
def export_project(
    project_id: str,
    db: DbSession,
    organization: CurrentOrganization,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProjectExport:
    project = _load_project(db, organization, project_id)
    detail = service.project_detail(db, project)
    generator = f"{settings.app_name} {settings.app_version}"
    return service.export_project(project, detail.config, generator)
