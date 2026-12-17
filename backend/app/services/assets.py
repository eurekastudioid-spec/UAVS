"""Asset service: folder scan, upsert, cleanup, and thumbnail lookup."""

from __future__ import annotations

from contextlib import suppress
from pathlib import Path

from engine.scanner import ScanError, ScanLimitExceeded, scan_folder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.identity import AuditLog, Organization
from app.models.projects import Asset, Project
from app.schemas.assets import AssetKind, AssetResponse, AssetScanResponse
from app.schemas.projects import as_utc


class AssetScanError(Exception):
    """The scan request is invalid (missing folder, limit exceeded, ...)."""


def _thumbnail_file(asset: Asset) -> str | None:
    metadata = asset.metadata_ or {}
    value = metadata.get("thumbnail_file")
    return value if isinstance(value, str) and value else None


def asset_to_response(asset: Asset, settings: Settings) -> AssetResponse:
    thumbnail_name = _thumbnail_file(asset)
    has_thumbnail = bool(
        thumbnail_name and (settings.thumbnail_dir / Path(thumbnail_name).name).is_file()
    )
    return AssetResponse(
        id=asset.id,
        projectId=asset.project_id,
        kind=asset.kind,  # type: ignore[arg-type]
        filename=asset.filename,
        relativePath=asset.relative_path,
        sizeBytes=asset.size_bytes,
        durationSeconds=asset.duration_seconds,
        sha256=asset.sha256,
        metadata=asset.metadata_ or {},
        isValid=asset.is_valid,
        validationError=asset.validation_error,
        hasThumbnail=has_thumbnail,
        createdAt=as_utc(asset.created_at),
        updatedAt=as_utc(asset.updated_at),
    )


def list_assets(db: Session, project: Project, settings: Settings) -> list[AssetResponse]:
    rows = db.scalars(
        select(Asset)
        .where(Asset.project_id == project.id)
        .order_by(Asset.kind.asc(), Asset.relative_path.asc())
    ).all()
    return [asset_to_response(asset, settings) for asset in rows]


def _remove_thumbnail(thumbnail_dir: Path, asset: Asset) -> None:
    name = _thumbnail_file(asset)
    if not name:
        return
    path = thumbnail_dir / Path(name).name
    # A leftover thumbnail file must not fail the scan.
    with suppress(OSError):
        path.unlink(missing_ok=True)


def scan_project_assets(
    db: Session,
    organization: Organization,
    project: Project,
    settings: Settings,
    *,
    folder: str,
    kind: AssetKind,
) -> AssetScanResponse:
    try:
        result = scan_folder(
            folder,
            settings.thumbnail_dir,
            kinds=[kind],
            namespace=project.id,
            max_files=settings.asset_scan_max_files,
            ffmpeg=settings.ffmpeg_path or None,
        )
    except ScanLimitExceeded as exc:
        raise AssetScanError(str(exc)) from exc
    except ScanError as exc:
        raise AssetScanError(str(exc)) from exc

    # Only assets of the scanned kind are synchronised. Visual assets stay untouched
    # when an audio folder is scanned, and the other way around.
    existing = {
        asset.relative_path: asset
        for asset in db.scalars(
            select(Asset).where(Asset.project_id == project.id, Asset.kind == kind)
        ).all()
    }

    added = updated = removed = 0
    invalid = 0
    seen: set[str] = set()

    for item in result.items:
        seen.add(item.relative_path)
        asset = existing.get(item.relative_path)
        if asset is None:
            asset = Asset(project_id=project.id, relative_path=item.relative_path, kind=item.kind)
            db.add(asset)
            added += 1
        else:
            updated += 1
            old_thumbnail = _thumbnail_file(asset)
            if old_thumbnail and old_thumbnail != item.thumbnail_file:
                _remove_thumbnail(settings.thumbnail_dir, asset)

        metadata = dict(item.metadata)
        metadata["sourceFolder"] = folder
        metadata["absolutePath"] = str(
            Path(folder).expanduser() / Path(*item.relative_path.split("/")[1:])
        )
        if item.thumbnail_file:
            metadata["thumbnail_file"] = item.thumbnail_file
        asset.kind = item.kind
        asset.filename = item.filename
        asset.size_bytes = item.size_bytes
        asset.duration_seconds = item.duration_seconds
        asset.sha256 = item.sha256
        asset.metadata_ = metadata
        asset.is_valid = item.is_valid
        asset.validation_error = item.validation_error
        if not item.is_valid:
            invalid += 1

    for relative_path, asset in existing.items():
        if relative_path in seen:
            continue
        _remove_thumbnail(settings.thumbnail_dir, asset)
        db.delete(asset)
        removed += 1

    db.add(
        AuditLog(
            organization_id=organization.id,
            action="project.assets.scanned",
            entity_type="project",
            entity_id=project.id,
            details={
                "folder": result.folder,
                "kind": kind,
                "scanned": len(result.items),
                "added": added,
                "updated": updated,
                "removed": removed,
                "invalid": invalid,
            },
        )
    )
    db.commit()

    assets = list_assets(db, project, settings)
    return AssetScanResponse(
        folder=result.folder,
        kind=kind,
        scanned=len(result.items),
        added=added,
        updated=updated,
        removed=removed,
        invalid=invalid,
        skippedFiles=result.skipped_files,
        assets=assets,
    )


def get_asset_thumbnail_path(
    db: Session, project: Project, asset_id: str, settings: Settings
) -> Path | None:
    asset = db.get(Asset, asset_id)
    if asset is None or asset.project_id != project.id:
        return None
    name = _thumbnail_file(asset)
    if not name:
        return None
    path = settings.thumbnail_dir / Path(name).name
    return path if path.is_file() else None


def get_asset_audio_path(db: Session, project: Project, asset_id: str) -> Path | None:
    asset = db.get(Asset, asset_id)
    if asset is None or asset.project_id != project.id or asset.kind != "audio":
        return None
    from app.services import audio as audio_service

    try:
        path = audio_service._asset_source_path(asset)
    except Exception:
        return None
    return path if path.is_file() else None
