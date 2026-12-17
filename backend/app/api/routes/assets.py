"""Asset endpoints: folder scan, asset list, and thumbnails scoped to a project."""

from __future__ import annotations

import mimetypes
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.identity import Organization
from app.schemas.assets import AssetListResponse, AssetScanRequest, AssetScanResponse
from app.services import assets as service
from app.services import projects as project_service

router = APIRouter(prefix="/projects/{project_id}", tags=["assets"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _load_project(db: Session, organization: Organization, project_id: str):
    try:
        return project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Proyek tidak ditemukan."
        ) from exc


@router.get("/assets", response_model=AssetListResponse, summary="Daftar aset proyek")
def list_assets(
    project_id: str, db: DbSession, organization: CurrentOrganization, settings: AppSettings
) -> AssetListResponse:
    project = _load_project(db, organization, project_id)
    items = service.list_assets(db, project, settings)
    return AssetListResponse(items=items, total=len(items))


@router.post("/scan", response_model=AssetScanResponse, summary="Pindai folder bahan proyek")
def scan_assets(
    project_id: str,
    payload: AssetScanRequest,
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> AssetScanResponse:
    project = _load_project(db, organization, project_id)
    try:
        return service.scan_project_assets(
            db, organization, project, settings, folder=payload.folder, kind=payload.kind
        )
    except service.AssetScanError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/assets/{asset_id}/thumbnail",
    response_class=FileResponse,
    summary="Thumbnail aset (JPEG)",
    responses={200: {"content": {"image/jpeg": {}}}, 404: {"description": "Tidak tersedia"}},
)
def get_asset_thumbnail(
    project_id: str,
    asset_id: str,
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> FileResponse:
    project = _load_project(db, organization, project_id)
    path = service.get_asset_thumbnail_path(db, project, asset_id, settings)
    if path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Thumbnail tidak tersedia untuk aset ini."
        )
    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=60"},
    )


@router.get(
    "/assets/{asset_id}/audio",
    response_class=FileResponse,
    summary="Stream audio aset",
    responses={200: {"content": {"audio/*": {}}}, 404: {"description": "Tidak tersedia"}},
)
def get_asset_audio(
    project_id: str,
    asset_id: str,
    db: DbSession,
    organization: CurrentOrganization,
) -> FileResponse:
    project = _load_project(db, organization, project_id)
    path = service.get_asset_audio_path(db, project, asset_id)
    if path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Audio aset tidak tersedia."
        )
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=60"},
    )

