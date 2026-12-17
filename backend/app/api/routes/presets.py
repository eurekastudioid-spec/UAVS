"""Preset endpoints: list, create from configuration, delete user presets."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.db.session import get_db
from app.models.identity import Organization
from app.models.projects import Preset
from app.schemas.projects import PresetCreate, PresetListResponse, PresetResponse
from app.services import presets as service

router = APIRouter(prefix="/presets", tags=["presets"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]


@router.get("", response_model=PresetListResponse, summary="Daftar preset")
def list_presets(db: DbSession, organization: CurrentOrganization) -> PresetListResponse:
    items = [service.preset_to_response(preset) for preset in service.list_presets(db, organization)]
    return PresetListResponse(items=items, total=len(items))


@router.post(
    "",
    response_model=PresetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Simpan preset baru",
)
def create_preset(
    payload: PresetCreate, db: DbSession, organization: CurrentOrganization
) -> PresetResponse:
    try:
        preset = service.create_preset(db, organization, payload)
    except service.PresetConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return service.preset_to_response(preset)


@router.delete(
    "/{preset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Hapus preset milik pengguna",
)
def delete_preset(
    preset_id: str, db: DbSession, organization: CurrentOrganization
) -> Response:
    preset = db.get(Preset, preset_id)
    if preset is None or preset.organization_id != organization.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset tidak ditemukan.")
    try:
        service.delete_preset(db, organization, preset)
    except service.PresetProtectedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
