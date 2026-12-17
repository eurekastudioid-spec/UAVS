"""Preset service: built-in and user presets for project configuration."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import AuditLog, Organization
from app.models.projects import CURRENT_SCHEMA_VERSION, Preset
from app.schemas.projects import (
    PresetCreate,
    PresetPayload,
    PresetResponse,
    ProjectPlaylist,
    ProjectRender,
    as_utc,
)

PRESET_KIND = "project_config"

# Built-in presets are real, complete starting points. They contain no fake media.
BUILTIN_PRESETS: tuple[tuple[str, PresetPayload], ...] = (
    (
        "YouTube 1080p 30fps",
        PresetPayload(
            render=ProjectRender(
                resolution="1080p",
                fps=30,
                videoCodec="h264",
                encoder="auto",
                rateControl="vbr",
                bitrateKbps=10_000,
                audioBitrateKbps=192,
            ),
            playlist=ProjectPlaylist(
                mode="L1",
                shuffle=False,
                pinTopThree=False,
                allowDuplicates=False,
                targetDurationSeconds=None,
                randomSeed=None,
            ),
        ),
    ),
    (
        "YouTube 1080p 60fps",
        PresetPayload(
            render=ProjectRender(
                resolution="1080p",
                fps=60,
                videoCodec="h264",
                encoder="auto",
                rateControl="vbr",
                bitrateKbps=16_000,
                audioBitrateKbps=192,
            ),
            playlist=ProjectPlaylist(
                mode="L2",
                shuffle=True,
                pinTopThree=False,
                allowDuplicates=False,
                targetDurationSeconds=None,
                randomSeed=None,
            ),
        ),
    ),
    (
        "YouTube 4K 60fps H.265",
        PresetPayload(
            render=ProjectRender(
                resolution="2160p",
                fps=60,
                videoCodec="h265",
                encoder="auto",
                rateControl="vbr",
                bitrateKbps=45_000,
                audioBitrateKbps=256,
            ),
            playlist=ProjectPlaylist(
                mode="L2",
                shuffle=True,
                pinTopThree=True,
                allowDuplicates=False,
                targetDurationSeconds=None,
                randomSeed=None,
            ),
        ),
    ),
)


class PresetError(Exception):
    """Base error for preset operations."""


class PresetConflictError(PresetError):
    """A preset with the same name already exists in the organization."""


class PresetProtectedError(PresetError):
    """A built-in preset cannot be deleted."""


def seed_builtin_presets(db: Session, organization: Organization) -> None:
    existing_names = set(
        db.scalars(
            select(Preset.name).where(
                Preset.organization_id == organization.id, Preset.kind == PRESET_KIND
            )
        ).all()
    )
    for name, payload in BUILTIN_PRESETS:
        if name in existing_names:
            continue
        db.add(
            Preset(
                organization_id=organization.id,
                name=name,
                kind=PRESET_KIND,
                schema_version=CURRENT_SCHEMA_VERSION,
                config=payload.model_dump(mode="json"),
                is_builtin=True,
            )
        )


def preset_to_response(preset: Preset) -> PresetResponse:
    return PresetResponse(
        id=preset.id,
        name=preset.name,
        kind=preset.kind,
        schemaVersion=preset.schema_version,
        isBuiltin=preset.is_builtin,
        config=PresetPayload.model_validate(preset.config),
        createdAt=as_utc(preset.created_at),
        updatedAt=as_utc(preset.updated_at),
    )


def list_presets(db: Session, organization: Organization) -> list[Preset]:
    return list(
        db.scalars(
            select(Preset)
            .where(Preset.organization_id == organization.id, Preset.kind == PRESET_KIND)
            .order_by(Preset.is_builtin.desc(), Preset.name.asc())
        ).all()
    )


def create_preset(db: Session, organization: Organization, payload: PresetCreate) -> Preset:
    existing = db.scalar(
        select(Preset).where(
            Preset.organization_id == organization.id,
            Preset.kind == PRESET_KIND,
            Preset.name == payload.name,
        )
    )
    if existing is not None:
        raise PresetConflictError(f"Preset bernama '{payload.name}' sudah ada.")

    preset = Preset(
        organization_id=organization.id,
        name=payload.name,
        kind=PRESET_KIND,
        schema_version=CURRENT_SCHEMA_VERSION,
        config=payload.config.model_dump(mode="json"),
        is_builtin=False,
    )
    db.add(preset)
    db.flush()
    db.add(
        AuditLog(
            organization_id=organization.id,
            action="preset.created",
            entity_type="preset",
            entity_id=preset.id,
            details={"name": preset.name},
        )
    )
    db.commit()
    db.refresh(preset)
    return preset


def delete_preset(db: Session, organization: Organization, preset: Preset) -> None:
    if preset.is_builtin:
        raise PresetProtectedError("Preset bawaan tidak dapat dihapus.")
    preset_name = preset.name
    preset_id = preset.id
    db.delete(preset)
    db.add(
        AuditLog(
            organization_id=organization.id,
            action="preset.deleted",
            entity_type="preset",
            entity_id=preset_id,
            details={"name": preset_name},
        )
    )
    db.commit()
