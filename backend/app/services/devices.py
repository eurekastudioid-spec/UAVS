from __future__ import annotations

import hashlib
import logging
import secrets
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import SessionLocal
from app.models.identity import Device, DeviceCommand
from app.schemas.devices import (
    DeviceCommandCreateRequest,
    DeviceHeartbeatRequest,
    DeviceRegisterRequest,
)

logger = logging.getLogger(__name__)

ACTIVE_COMMAND_STATUSES = ("pending", "running", "started")
TERMINAL_COMMAND_STATUSES = {"succeeded", "failed", "cancelled", "completed"}
_watchdog_thread: threading.Thread | None = None
_watchdog_lock = threading.Lock()
_watchdog_session_factory: Callable[[], Session] | None = None
_watchdog_settings: Settings | None = None


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)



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
    # Late reports from a desktop that already lost its lease must not revive the command or job.
    if command.status in TERMINAL_COMMAND_STATUSES:
        return command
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

    # Re-check the live status before committing: another worker may have
    # reclaimed this command while the report was being processed.
    fresh_status = db.scalar(
        select(DeviceCommand.status).where(DeviceCommand.id == command.id)
    )
    if (
        fresh_status in TERMINAL_COMMAND_STATUSES
        and fresh_status != status
    ):
        db.rollback()
        refreshed = db.get(DeviceCommand, command_id)
        return refreshed

    db.commit()
    db.refresh(command)
    db.refresh(device)
    return command


def reclaim_stale_commands(
    db: Session, timeout_seconds: float, *, now: datetime | None = None
) -> list[str]:
    """Fail desktop commands whose lease expired and fail their queued/running render jobs."""
    if timeout_seconds <= 0:
        return []
    from app.models.render import RenderJob, RenderLog
    from app.services import render as render_service

    current = _as_utc(now) if now is not None else datetime.now(UTC)
    rows = list(
        db.scalars(
            select(DeviceCommand).where(DeviceCommand.status.in_(ACTIVE_COMMAND_STATUSES))
        ).all()
    )
    reclaimed: list[str] = []
    touched_devices: set[str] = set()
    for command in rows:
        last_seen = _as_utc(command.updated_at)
        if (current - last_seen).total_seconds() < timeout_seconds:
            continue
        # Re-check the live status so a command reclaimed by another worker or
        # reported by the desktop in the meantime is not overwritten.
        fresh_status = db.scalar(
            select(DeviceCommand.status).where(DeviceCommand.id == command.id)
        )
        if fresh_status not in ACTIVE_COMMAND_STATUSES:
            continue
        message = (
            "Perintah desktop kedaluwarsa: tidak ada aktivitas selama "
            f"{int(timeout_seconds)} detik."
        )
        command.status = "failed"
        command.error = message
        command.log = message
        touched_devices.add(command.device_id)
        payload = command.payload or {}
        job_id = payload.get("jobId")
        if command.command_type == "render" and isinstance(job_id, str):
            job = db.get(RenderJob, job_id)
            if (
                job is not None
                and job.device_id == command.device_id
                and job.status in {"queued", "running"}
            ):
                job.status = "failed"
                job.error = message
                job.completed_at = current
                db.add(RenderLog(job_id=job.id, level="error", message=message))
                db.flush()
                if job.batch_id:
                    render_service.refresh_batch_status(db, job.batch_id)
        reclaimed.append(command.id)
    if not reclaimed:
        return []
    db.flush()
    for device_id in touched_devices:
        remaining = db.scalar(
            select(func.count())
            .select_from(DeviceCommand)
            .where(
                DeviceCommand.device_id == device_id,
                DeviceCommand.status.in_(ACTIVE_COMMAND_STATUSES),
            )
        )
        device = db.get(Device, device_id)
        if device is not None and device.status == "busy" and not remaining:
            device.status = "online"
    db.commit()
    return reclaimed


def _resolved_watchdog_session_factory() -> Callable[[], Session]:
    return _watchdog_session_factory if _watchdog_session_factory is not None else SessionLocal


def _resolved_watchdog_settings() -> Settings:
    return _watchdog_settings if _watchdog_settings is not None else get_settings()


def _command_watchdog_loop() -> None:
    while True:
        settings = _resolved_watchdog_settings()
        timeout_seconds = float(settings.device_command_timeout_seconds)
        if timeout_seconds <= 0:
            return
        try:
            factory = _resolved_watchdog_session_factory()
            with factory() as db:
                reclaimed = reclaim_stale_commands(db, timeout_seconds)
                if reclaimed:
                    logger.warning("Reclaimed %d stale device commands.", len(reclaimed))
        except Exception:  # pragma: no cover - defensive
            logger.exception("Device command watchdog check failed.")
        interval = float(settings.device_command_reclaim_interval_seconds)
        if interval <= 0:
            interval = 30.0
        time.sleep(max(0.05, min(60.0, interval)))


def start_command_watchdog(
    settings: Settings | None = None,
    session_factory: Callable[[], Session] | None = None,
) -> None:
    """Start the background worker that reclaims stale desktop render commands."""
    global _watchdog_thread, _watchdog_settings, _watchdog_session_factory
    with _watchdog_lock:
        if settings is not None:
            _watchdog_settings = settings
        if session_factory is not None:
            _watchdog_session_factory = session_factory
        if (_watchdog_settings or get_settings()).device_command_timeout_seconds <= 0:
            return
        if _watchdog_thread is not None and _watchdog_thread.is_alive():
            return
        _watchdog_thread = threading.Thread(
            target=_command_watchdog_loop, name="device-command-watchdog", daemon=True
        )
        _watchdog_thread.start()
