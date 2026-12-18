"""Logo overlay service (PHASE 11)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import AuditLog, Organization
from app.models.lyrics import Overlay
from app.models.projects import Asset, Project
from app.schemas.overlays import OverlayConfig, OverlayCreate, OverlayResponse, OverlayUpdate
from app.services import audio as audio_service

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


class OverlayServiceError(Exception):
    """Raised for invalid overlay operations."""


class OverlayNotFoundError(Exception):
    """The overlay does not exist in this project."""


def _audit(
    db: Session,
    organization: Organization,
    action: str,
    entity_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            organization_id=organization.id,
            action=action,
            entity_type="overlay",
            entity_id=entity_id,
            details=details or {},
        )
    )


def _validate_asset(db: Session, project: Project, asset_id: str) -> Asset:
    asset = db.get(Asset, asset_id)
    if asset is None or asset.project_id != project.id:
        raise OverlayServiceError("Aset tidak ditemukan di proyek ini.")
    if asset.kind != "visual" or Path(asset.filename).suffix.lower() not in IMAGE_EXTENSIONS:
        raise OverlayServiceError(
            "Overlay logo harus memakai aset gambar (PNG, JPG, WebP, atau BMP)."
        )
    if not asset.is_valid:
        raise OverlayServiceError("Aset gambar tidak valid.")
    return asset


def _config_for(overlay: Overlay) -> OverlayConfig:
    try:
        return OverlayConfig.model_validate(overlay.config or {})
    except ValueError:
        return OverlayConfig()


def _response(overlay: Overlay) -> OverlayResponse:
    return OverlayResponse(
        id=overlay.id,
        projectId=overlay.project_id,
        name=overlay.name,
        kind=overlay.kind,
        assetId=overlay.asset_id,
        enabled=overlay.enabled,
        config=_config_for(overlay),
        createdAt=overlay.created_at,
        updatedAt=overlay.updated_at,
    )


def list_overlays(db: Session, project: Project) -> list[OverlayResponse]:
    rows = db.scalars(
        select(Overlay)
        .where(Overlay.project_id == project.id)
        .order_by(Overlay.created_at, Overlay.id)
    ).all()
    return [_response(row) for row in rows]


def get_overlay(db: Session, project: Project, overlay_id: str) -> Overlay:
    row = db.get(Overlay, overlay_id)
    if row is None or row.project_id != project.id:
        raise OverlayNotFoundError(overlay_id)
    return row


def create_overlay(
    db: Session, organization: Organization, project: Project, payload: OverlayCreate
) -> OverlayResponse:
    _validate_asset(db, project, payload.assetId)
    overlay = Overlay(
        project_id=project.id,
        asset_id=payload.assetId,
        name=payload.name,
        kind="image",
        enabled=payload.enabled,
        config=payload.config.model_dump(mode="json"),
    )
    db.add(overlay)
    db.flush()
    _audit(db, organization, "overlay.created", overlay.id, {"name": overlay.name})
    db.commit()
    db.refresh(overlay)
    return _response(overlay)


def update_overlay(
    db: Session,
    organization: Organization,
    project: Project,
    overlay: Overlay,
    payload: OverlayUpdate,
) -> OverlayResponse:
    if payload.assetId is not None:
        _validate_asset(db, project, payload.assetId)
        overlay.asset_id = payload.assetId
    if payload.name is not None:
        overlay.name = payload.name
    if payload.enabled is not None:
        overlay.enabled = payload.enabled
    if payload.config is not None:
        overlay.config = payload.config.model_dump(mode="json")
    db.flush()
    _audit(
        db,
        organization,
        "overlay.updated",
        overlay.id,
        {"name": overlay.name, "enabled": overlay.enabled},
    )
    db.commit()
    db.refresh(overlay)
    return _response(overlay)


def delete_overlay(
    db: Session, organization: Organization, project: Project, overlay: Overlay
) -> None:
    overlay_id = overlay.id
    db.delete(overlay)
    db.flush()
    _audit(db, organization, "overlay.deleted", overlay_id)
    db.commit()


def render_overlays(db: Session, project: Project) -> list[dict[str, Any]]:
    """Return enabled image overlays with resolved file paths for FFmpeg."""
    rows = db.scalars(
        select(Overlay)
        .where(Overlay.project_id == project.id, Overlay.enabled.is_(True))
        .order_by(Overlay.created_at, Overlay.id)
    ).all()
    result: list[dict[str, Any]] = []
    for row in rows:
        if row.kind != "image" or row.asset_id is None:
            continue
        asset = db.get(Asset, row.asset_id)
        if asset is None or not asset.is_valid:
            continue
        try:
            path = audio_service._asset_source_path(asset)
        except Exception:
            continue
        if not path.is_file():
            continue
        config = _config_for(row)
        result.append(
            {
                "id": row.id,
                "asset_id": asset.id,
                "path": path,
                **config.model_dump(),
            }
        )
    return result
