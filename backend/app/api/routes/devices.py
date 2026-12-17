from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization, get_db
from app.core.config import Settings, get_settings
from app.models.identity import Device, DeviceCommand
from app.models.projects import Asset, Project
from app.schemas.devices import (
    DeviceCommandCreateRequest,
    DeviceCommandResponse,
    DeviceCommandResultRequest,
    DeviceHeartbeatRequest,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    DeviceResponse,
)
from app.services import audio as audio_service
from app.services import devices as device_service

router = APIRouter(prefix="/devices", tags=["devices"])
project_router = APIRouter(prefix="/devices", tags=["devices"])


def _device_to_response(device: Device) -> DeviceResponse:
    return DeviceResponse(
        id=device.id,
        organizationId=device.organization_id,
        name=device.name,
        fingerprint=device.fingerprint,
        platform=device.platform,
        appVersion=device.app_version,
        status=device.status,
        lastSeenAt=device.last_seen_at,
        createdAt=device.created_at,
        updatedAt=device.updated_at,
    )


def _command_to_response(command) -> DeviceCommandResponse:
    return DeviceCommandResponse(
        id=command.id,
        deviceId=command.device_id,
        organizationId=command.organization_id,
        commandType=command.command_type,
        payload=command.payload,
        status=command.status,
        progress=command.progress,
        log=command.log,
        result=command.result,
        error=command.error,
        createdAt=command.created_at,
        updatedAt=command.updated_at,
    )


def _authenticate(
    db: Session, device_id: str, x_device_token: str | None
) -> Device:
    if not x_device_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token perangkat wajib diisi.")
    device = device_service.authenticate_device(db, device_id, x_device_token)
    if device is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token perangkat tidak valid.")
    return device


@router.post("/register", response_model=DeviceRegisterResponse, status_code=201)
def register_device(
    payload: DeviceRegisterRequest,
    db: Session = Depends(get_db),
    organization = Depends(get_current_organization),
) -> DeviceRegisterResponse:
    try:
        device, token = device_service.register_device(db, organization.id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return DeviceRegisterResponse(device=_device_to_response(device), deviceToken=token)


@router.get("", response_model=list[DeviceResponse])
def list_devices(
    db: Session = Depends(get_db),
    organization = Depends(get_current_organization),
) -> list[DeviceResponse]:
    return [_device_to_response(item) for item in device_service.list_devices(db, organization.id)]


@router.get("/{device_id}", response_model=DeviceResponse)
def get_device(
    device_id: str,
    db: Session = Depends(get_db),
    organization = Depends(get_current_organization),
) -> DeviceResponse:
    device = device_service.get_device(db, organization.id, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Perangkat tidak ditemukan.")
    return _device_to_response(device)


@router.delete("/{device_id}", status_code=204)
def revoke_device(
    device_id: str,
    db: Session = Depends(get_db),
    organization = Depends(get_current_organization),
) -> None:
    device = device_service.revoke_device(db, organization.id, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Perangkat tidak ditemukan.")
    return None


@router.post("/{device_id}/heartbeat", response_model=DeviceResponse)
def heartbeat(
    device_id: str,
    payload: DeviceHeartbeatRequest,
    db: Session = Depends(get_db),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> DeviceResponse:
    device = _authenticate(db, device_id, x_device_token)
    updated = device_service.heartbeat(db, device, payload)
    return _device_to_response(updated)


@router.post("/{device_id}/commands", response_model=DeviceCommandResponse, status_code=201)
def enqueue_command(
    device_id: str,
    payload: DeviceCommandCreateRequest,
    db: Session = Depends(get_db),
    organization = Depends(get_current_organization),
) -> DeviceCommandResponse:
    device = device_service.get_device(db, organization.id, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Perangkat tidak ditemukan.")
    command = device_service.enqueue_command(db, device, payload)
    return _command_to_response(command)


@router.get("/{device_id}/commands", response_model=list[DeviceCommandResponse])
def list_commands(
    device_id: str,
    status: str | None = None,
    db: Session = Depends(get_db),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> list[DeviceCommandResponse]:
    device = _authenticate(db, device_id, x_device_token)
    commands = device_service.list_commands(db, device, status)
    return [_command_to_response(item) for item in commands]


@router.get("/{device_id}/commands/{command_id}/render-spec")
def get_render_spec(
    device_id: str,
    command_id: str,
    db: Session = Depends(get_db),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    settings: Settings = Depends(get_settings),
) -> dict:
    device = _authenticate(db, device_id, x_device_token)
    command = db.get(DeviceCommand, command_id)
    if command is None or command.device_id != device.id or command.command_type != "render":
        raise HTTPException(status_code=404, detail="Perintah render tidak ditemukan.")
    payload = command.payload or {}
    job_id = payload.get("jobId")
    project_id = payload.get("projectId")
    if not isinstance(job_id, str) or not isinstance(project_id, str):
        raise HTTPException(status_code=400, detail="Payload perintah render tidak valid.")
    from app.models.identity import Organization
    from app.services import projects as project_service
    from app.services import render as render_service

    organization = db.get(Organization, device.organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Organisasi tidak ditemukan.")
    try:
        project = project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.") from exc
    try:
        return render_service.get_render_spec(db, organization, project, job_id, settings)
    except render_service.RenderServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{device_id}/assets/{asset_id}/file", response_class=FileResponse)
def get_device_asset_file(
    device_id: str,
    asset_id: str,
    project_id: str,
    db: Session = Depends(get_db),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> FileResponse:
    device = _authenticate(db, device_id, x_device_token)
    asset = db.get(Asset, asset_id)
    if asset is None or asset.project_id != project_id:
        raise HTTPException(status_code=404, detail="Aset tidak ditemukan.")
    project = db.get(Project, project_id)
    if project is None or project.organization_id != device.organization_id:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    try:
        path = audio_service._asset_source_path(asset)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Path aset tidak tersedia.") from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File aset tidak tersedia.")
    media_type = "application/octet-stream"
    return FileResponse(path, media_type=media_type)


@router.post("/{device_id}/commands/{command_id}/result", response_model=DeviceCommandResponse)
def report_command_result(
    device_id: str,
    command_id: str,
    payload: DeviceCommandResultRequest,
    db: Session = Depends(get_db),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> DeviceCommandResponse:
    device = _authenticate(db, device_id, x_device_token)
    command = device_service.update_command_result(
        db,
        device,
        command_id,
        payload.status,
        payload.progress,
        payload.log,
        payload.result,
        payload.error,
    )
    if command is None:
        raise HTTPException(status_code=404, detail="Perintah tidak ditemukan.")
    return _command_to_response(command)
