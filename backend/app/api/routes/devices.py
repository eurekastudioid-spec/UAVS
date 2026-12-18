from __future__ import annotations

import os
import threading
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_organization, get_db
from app.core.config import Settings, get_settings
from app.models.identity import Device, DeviceCommand
from app.models.projects import Asset, Project
from app.models.render import RenderJob
from app.schemas.auth import DeviceLicenseResponse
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
from app.services import licenses
from app.services import render as render_service

router = APIRouter(prefix="/devices", tags=["devices"])
project_router = APIRouter(prefix="/devices", tags=["devices"])

_TERMINAL_COMMAND_STATUSES = {"succeeded", "failed", "cancelled", "completed"}
_TERMINAL_JOB_STATUSES = {"completed", "failed", "cancelled"}
_ACTIVE_UPLOADS: set[str] = set()
_ACTIVE_UPLOADS_LOCK = threading.Lock()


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
    settings: Settings = Depends(get_settings),
) -> DeviceRegisterResponse:
    try:
        licenses.enforce_limit(
            db,
            organization,
            "devices",
            settings,
            exclude_device_fingerprint=payload.fingerprint,
        )
    except licenses.LicenseLimitError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    try:
        device, token = device_service.register_device(db, organization.id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    licenses.record_audit(
        db,
        action="device.registered",
        organization_id=organization.id,
        entity_type="device",
        entity_id=device.id,
        details={"name": device.name, "platform": device.platform},
    )
    db.commit()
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


@router.post("/{device_id}/license/validate", response_model=DeviceLicenseResponse)
def validate_device_license(
    device_id: str,
    db: Session = Depends(get_db),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    settings: Settings = Depends(get_settings),
) -> DeviceLicenseResponse:
    device = _authenticate(db, device_id, x_device_token)
    from app.models.identity import Organization

    organization = db.get(Organization, device.organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="Organisasi tidak ditemukan.")
    summary = licenses.license_summary(db, organization, settings)
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    grace = int(summary["offlineGraceHours"])
    return DeviceLicenseResponse(
        valid=bool(summary["valid"]),
        plan=str(summary["plan"]),
        status=str(summary["status"]),
        expiresAt=summary["expiresAt"],
        trialEndsAt=summary["trialEndsAt"],
        offlineGraceHours=grace,
        offlineValidUntil=now + timedelta(hours=grace) if summary["valid"] else None,
        features=summary["features"],
    )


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
    project_id: str = Query(..., alias="projectId"),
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


@router.post("/{device_id}/commands/{command_id}/output")
async def upload_command_output(
    device_id: str,
    command_id: str,
    request: Request,
    db: Session = Depends(get_db),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    device = _authenticate(db, device_id, x_device_token)
    command = db.get(DeviceCommand, command_id)
    if command is None or command.device_id != device.id or command.command_type != "render":
        raise HTTPException(status_code=404, detail="Perintah render tidak ditemukan.")
    payload = command.payload or {}
    job_id = payload.get("jobId")
    project_id = payload.get("projectId")
    if not isinstance(job_id, str) or not isinstance(project_id, str):
        raise HTTPException(status_code=400, detail="Payload perintah render tidak valid.")
    project = db.get(Project, project_id)
    if project is None or project.organization_id != device.organization_id:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    job = db.get(RenderJob, job_id)
    if job is None or job.project_id != project.id or job.device_id != device.id:
        raise HTTPException(status_code=404, detail="Render job tidak ditemukan.")
    if command.status in _TERMINAL_COMMAND_STATUSES:
        raise HTTPException(status_code=409, detail="Perintah sudah selesai; upload ulang ditolak.")
    if job.status in _TERMINAL_JOB_STATUSES:
        raise HTTPException(status_code=409, detail="Render job sudah selesai; upload ulang ditolak.")
    with _ACTIVE_UPLOADS_LOCK:
        if command.id in _ACTIVE_UPLOADS:
            raise HTTPException(status_code=409, detail="Upload output untuk perintah ini sedang berjalan.")
        _ACTIVE_UPLOADS.add(command.id)
    temp: Path | None = None
    try:
        max_bytes = settings.render_output_max_bytes
        declared_length = request.headers.get("content-length")
        if declared_length is not None:
            try:
                declared = int(declared_length)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Header Content-Length tidak valid.") from exc
            if declared > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"File output melebihi batas {max_bytes} byte.",
                )
        output_dir = settings.render_output_dir / project.id / job_id
        output_dir.mkdir(parents=True, exist_ok=True)
        target = output_dir / f"{job_id}.mp4"
        temp = output_dir / f"{job_id}.{uuid.uuid4().hex}.part"
        total = 0
        with temp.open("wb") as handle:
            async for chunk in request.stream():
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File output melebihi batas {max_bytes} byte.",
                    )
                handle.write(chunk)
        if total == 0:
            raise HTTPException(status_code=400, detail="File output kosong.")
        try:
            info = await run_in_threadpool(render_service.validate_render_output, temp, settings)
        except render_service.FFprobeNotFoundError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except render_service.RenderOutputValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        db.refresh(command)
        db.refresh(job)
        if command.status in _TERMINAL_COMMAND_STATUSES:
            raise HTTPException(status_code=409, detail="Perintah sudah selesai; upload ulang ditolak.")
        if job.status in _TERMINAL_JOB_STATUSES:
            raise HTTPException(status_code=409, detail="Render job sudah selesai; upload ulang ditolak.")
        os.replace(temp, target)
        job.output_path = str(target)
        db.commit()
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
        with _ACTIVE_UPLOADS_LOCK:
            _ACTIVE_UPLOADS.discard(command.id)
    return {
        "outputPath": str(target),
        "size": total,
        "duration": info["duration"],
        "videoCodec": info["videoCodec"],
    }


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
