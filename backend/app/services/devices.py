from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import Device, DeviceCommand
from app.schemas.devices import (
    DeviceCommandCreateRequest,
    DeviceHeartbeatRequest,
    DeviceRegisterRequest,
)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _device_response(device: Device) -> dict[str, Any]:
    return {
        "id": device.id,
        "organizationId": device.organization_id,
        "name": device.name,
        "fingerprint": device.fingerprint,
        "platform": device.platform,
        "appVersion": device.app_version,
        "status": device.status,
        "lastSeenAt": device.last_seen_at,
        "createdAt": device.created_at,
        "updatedAt": device.updated_at,
    }


def register_device(
    db: Session, organization_id: str, payload: DeviceRegisterRequest
) -> tuple[Device, str]:
    device = db.scalar(
        select(Device).where(Device.fingerprint == payload.fingerprint)
    )
    token = secrets.token_urlsafe(32)
    if device is None:
        device = Device(
            organization_id=organization_id,
            name=payload.name,
            fingerprint=payload.fingerprint,
            platform=payload.platform,
            app_version=payload.appVersion,
            status="active",
            token_hash=_token_hash(token),
            last_seen_at=datetime.now(UTC),
        )
        db.add(device)
    else:
        if device.organization_id != organization_id:
            raise ValueError("Perangkat sudah terdaftar di organisasi lain.")
        device.name = payload.name
        device.platform = payload.platform
        device.app_version = payload.appVersion
        device.status = "active"
        device.token_hash = _token_hash(token)
        device.last_seen_at = datetime.now(UTC)
    db.commit()
    db.refresh(device)
    return device, token


def list_devices(db: Session, organization_id: str) -> list[Device]:
    return list(
        db.scalars(
            select(Device)
            .where(Device.organization_id == organization_id)
            .order_by(Device.created_at.desc())
        ).all()
    )


def get_device(db: Session, organization_id: str, device_id: str) -> Device | None:
    device = db.get(Device, device_id)
    if device is None or device.organization_id != organization_id:
        return None
    return device


def revoke_device(db: Session, organization_id: str, device_id: str) -> Device | None:
    device = get_device(db, organization_id, device_id)
    if device is None:
        return None
    device.status = "revoked"
    device.token_hash = None
    db.commit()
    db.refresh(device)
    return device


def authenticate_device(db: Session, device_id: str, token: str) -> Device | None:
    device = db.get(Device, device_id)
    if device is None or device.token_hash is None:
        return None
    if device.token_hash != _token_hash(token):
        return None
    if device.status in {"revoked", "pending"}:
        return None
    return device


def heartbeat(
    db: Session, device: Device, payload: DeviceHeartbeatRequest
) -> Device:
    device.last_seen_at = datetime.now(UTC)
    if payload.appVersion is not None:
        device.app_version = payload.appVersion
    if device.status != "revoked":
        device.status = "online"
    db.commit()
    db.refresh(device)
    return device


def enqueue_command(
    db: Session, device: Device, payload: DeviceCommandCreateRequest
) -> DeviceCommand:
    command = DeviceCommand(
        device_id=device.id,
        organization_id=device.organization_id,
        command_type=payload.commandType,
        payload=payload.payload,
        status="pending",
    )
    db.add(command)
    db.commit()
    db.refresh(command)
    return command


def list_commands(
    db: Session, device: Device, status: str | None = None
) -> list[DeviceCommand]:
    query = select(DeviceCommand).where(DeviceCommand.device_id == device.id)
    if status is not None:
        query = query.where(DeviceCommand.status == status)
    return list(db.scalars(query.order_by(DeviceCommand.created_at.asc())).all())


def update_command_result(
    db: Session,
    device: Device,
    command_id: str,
    status: str,
    progress: int,
    log: str | None,
    result: dict[str, Any] | None,
    error: str | None,
) -> DeviceCommand | None:
    command = db.get(DeviceCommand, command_id)
    if command is None or command.device_id != device.id:
        return None
    command.status = status
    command.progress = max(0, min(100, progress))
    command.log = log
    command.result = result
    command.error = error

    # Reflect command outcome in device connectivity/busy state.
    if status in {"running", "started", "pending"}:
        device.status = "busy"
    elif status in {"succeeded", "failed", "cancelled", "completed"}:
        device.status = "online"
    device.last_seen_at = datetime.now(UTC)

    # Sync render jobs dispatched to this device.
    if command.command_type == "render":
        job_id = (command.payload or {}).get("jobId")
        if isinstance(job_id, str):
            from app.models.render import RenderJob

            job = db.get(RenderJob, job_id)
            if job is not None and job.device_id == device.id:
                job.progress = float(command.progress)
                if status in {"running", "started"}:
                    job.status = "running"
                    if job.started_at is None:
                        job.started_at = datetime.now(UTC)
                elif status in {"succeeded", "completed"}:
                    job.status = "completed"
                    job.progress = 100.0
                    job.completed_at = datetime.now(UTC)
                    job.error = None
                    if isinstance(result, dict):
                        output_path = result.get("outputPath") or result.get("output_path")
                        if isinstance(output_path, str):
                            job.output_path = output_path
                elif status == "failed":
                    job.status = "failed"
                    job.completed_at = datetime.now(UTC)
                    job.error = error or command.error
                elif status == "cancelled":
                    job.status = "cancelled"
                    job.completed_at = datetime.now(UTC)

    db.commit()
    db.refresh(command)
    db.refresh(device)
    return command
