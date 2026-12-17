"""Visual Studio service (PHASE 5)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import AuditLog, Organization
from app.models.lyrics import VisualEffect
from app.models.projects import Project
from app.schemas.visual import VisualSettings

EFFECT_TYPE = "visual_settings"


def _audit(
    db: Session,
    organization: Organization,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            organization_id=organization.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
        )
    )


def get_visual_settings(db: Session, project: Project) -> VisualSettings:
    """Return stored visual settings, or defaults when none are saved."""
    row = db.scalar(
        select(VisualEffect)
        .where(
            VisualEffect.project_id == project.id,
            VisualEffect.target_type == "project",
            VisualEffect.effect_type == EFFECT_TYPE,
        )
        .order_by(VisualEffect.updated_at.desc())
    )
    if row is None:
        return VisualSettings()
    try:
        return VisualSettings.model_validate(row.params or {})
    except ValueError:
        return VisualSettings()


def save_visual_settings(
    db: Session,
    organization: Organization,
    project: Project,
    payload: VisualSettings,
) -> VisualSettings:
    """Replace the project visual settings with one validated row."""
    rows = list(
        db.scalars(
            select(VisualEffect).where(
                VisualEffect.project_id == project.id,
                VisualEffect.target_type == "project",
                VisualEffect.effect_type == EFFECT_TYPE,
            )
        ).all()
    )
    params = payload.model_dump(mode="json")
    if rows:
        row = rows[0]
        row.params = params
        row.enabled = True
        for extra in rows[1:]:
            db.delete(extra)
    else:
        row = VisualEffect(
            project_id=project.id,
            target_type="project",
            target_id=project.id,
            effect_type=EFFECT_TYPE,
            params=params,
            enabled=True,
        )
        db.add(row)
    db.flush()
    _audit(db, organization, "visual.settings.updated", "visual_effect", row.id, params)
    db.commit()
    return payload
