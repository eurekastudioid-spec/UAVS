"""Commercial plans, license keys, device limits, and usage limits."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.identity import AuditLog, Device, License, Organization
from app.models.projects import Project
from app.models.render import RenderJob

PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "label": "Free",
        "maxDevices": 1,
        "maxProjects": 3,
        "maxRendersPerMonth": 10,
        "features": {"hybridWorker": True, "youtubeAgent": False, "priorityRender": False},
    },
    "personal": {
        "label": "Personal",
        "maxDevices": 1,
        "maxProjects": 10,
        "maxRendersPerMonth": 100,
        "features": {"hybridWorker": True, "youtubeAgent": True, "priorityRender": False},
    },
    "pro": {
        "label": "Pro",
        "maxDevices": 3,
        "maxProjects": 50,
        "maxRendersPerMonth": 500,
        "features": {"hybridWorker": True, "youtubeAgent": True, "priorityRender": True},
    },
    "agency": {
        "label": "Agency",
        "maxDevices": 10,
        "maxProjects": 200,
        "maxRendersPerMonth": 2000,
        "features": {"hybridWorker": True, "youtubeAgent": True, "priorityRender": True},
    },
    "enterprise": {
        "label": "Enterprise",
        "maxDevices": 100,
        "maxProjects": None,
        "maxRendersPerMonth": None,
        "features": {"hybridWorker": True, "youtubeAgent": True, "priorityRender": True},
    },
}

TRIAL_PLAN = "pro"
TRIAL_DAYS = 14
KEY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
VALID_STATUSES = {"active", "trialing"}
LOCAL_PLAN = "local"


class LicenseError(Exception):
    """Raised when a license operation cannot be completed."""


class LicenseLimitError(Exception):
    """Raised when a plan usage limit blocks an action."""


def plan_definition(plan: str) -> dict[str, Any]:
    return PLANS.get(plan, PLANS["free"])


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def record_audit(
    db: Session,
    *,
    action: str,
    organization_id: str | None = None,
    user_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    db.add(
        AuditLog(
            organization_id=organization_id,
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
            ip_address=ip_address,
        )
    )


def license_hash_secret(settings: Settings) -> str:
    return settings.license_secret or settings.auth_secret


def hash_license_key(key: str, settings: Settings) -> str:
    normalized = "".join(key.split()).upper()
    return hmac.new(
        license_hash_secret(settings).encode("utf-8"),
        normalized.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_license_key() -> str:
    groups = ["".join(secrets.choice(KEY_ALPHABET) for _ in range(4)) for _ in range(4)]
    return "SATSET-" + "-".join(groups)


def current_license(db: Session, organization_id: str) -> License | None:
    """Return the license that currently applies to an organization.

    Valid licenses win over pending historical rows; superseded rows are ignored.
    """
    rows = list(
        db.scalars(
            select(License)
            .where(License.organization_id == organization_id, License.status != "superseded")
            .order_by(License.created_at.desc(), License.id.desc())
        ).all()
    )
    for row in rows:
        if row.status in VALID_STATUSES:
            return row
    return rows[0] if rows else None


def supersede_other_licenses(db: Session, organization_id: str, keep_id: str) -> None:
    """Mark older live licenses as superseded so one license applies at a time."""
    others = db.scalars(
        select(License).where(
            License.organization_id == organization_id,
            License.id != keep_id,
            License.status.in_(["active", "trialing", "pending"]),
        )
    ).all()
    for other in others:
        other.status = "superseded"


def effective_status(license: License | None, now: datetime | None = None) -> str:
    if license is None:
        return "none"
    moment = now or datetime.now(UTC)
    if license.status in {"suspended", "revoked", "superseded", "cancelled"}:
        return license.status
    expires_at = _as_utc(license.expires_at)
    if expires_at is not None and expires_at <= moment:
        return "expired"
    if license.status == "trialing":
        trial_ends_at = _as_utc(license.trial_ends_at)
        if trial_ends_at is not None and trial_ends_at <= moment:
            return "expired"
        return "trialing"
    if license.status in {"pending", "expired"}:
        return "expired" if license.status == "expired" else "inactive"
    return "active"


def is_valid_status(status: str) -> bool:
    return status in VALID_STATUSES


def _usage(db: Session, organization_id: str, now: datetime) -> dict[str, int]:
    projects = (
        db.scalar(select(func.count()).select_from(Project).where(Project.organization_id == organization_id))
        or 0
    )
    devices = (
        db.scalar(
            select(func.count())
            .select_from(Device)
            .where(Device.organization_id == organization_id, Device.status != "revoked")
        )
        or 0
    )
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    renders = (
        db.scalar(
            select(func.count())
            .select_from(RenderJob)
            .where(
                RenderJob.organization_id == organization_id,
                RenderJob.created_at >= month_start,
                RenderJob.status != "cancelled",
            )
        )
        or 0
    )
    return {"projects": int(projects), "devices": int(devices), "rendersThisMonth": int(renders)}


def license_summary(db: Session, organization: Organization, settings: Settings) -> dict[str, Any]:
    now = datetime.now(UTC)
    usage = _usage(db, organization.id, now)
    plan_def = plan_definition(organization.plan)
    if organization.plan == LOCAL_PLAN and current_license(db, organization.id) is None:
        return {
            "plan": LOCAL_PLAN,
            "planLabel": "Lokal (self-hosted)",
            "status": LOCAL_PLAN,
            "valid": True,
            "isLocal": True,
            "licenseId": None,
            "trialEndsAt": None,
            "expiresAt": None,
            "offlineGraceHours": 72,
            "maxDevices": None,
            "maxProjects": None,
            "maxRendersPerMonth": None,
            "features": dict(plan_def["features"]),
            "usage": usage,
        }

    license = current_license(db, organization.id)
    status = effective_status(license, now)
    plan = license.plan if license is not None else organization.plan
    plan_def = plan_definition(plan)
    features = dict(plan_def["features"])
    if license is not None and isinstance(license.features, dict):
        features.update(license.features)
    return {
        "plan": plan,
        "planLabel": plan_def["label"] if plan != LOCAL_PLAN else "Lokal (self-hosted)",
        "status": status,
        "valid": is_valid_status(status),
        "isLocal": False,
        "licenseId": license.id if license is not None else None,
        "trialEndsAt": _as_utc(license.trial_ends_at) if license is not None else None,
        "expiresAt": _as_utc(license.expires_at) if license is not None else None,
        "offlineGraceHours": license.offline_grace_hours if license is not None else 72,
        "maxDevices": license.max_devices
        if license is not None
        else plan_def["maxDevices"],
        "maxProjects": plan_def["maxProjects"],
        "maxRendersPerMonth": plan_def["maxRendersPerMonth"],
        "features": features,
        "usage": usage,
    }


def create_trial_license(db: Session, organization: Organization, settings: Settings) -> License:
    now = datetime.now(UTC)
    plan_def = plan_definition(TRIAL_PLAN)
    days = settings.license_trial_days if settings.license_trial_days > 0 else TRIAL_DAYS
    license = License(
        organization_id=organization.id,
        plan=TRIAL_PLAN,
        status="trialing",
        trial_ends_at=now + timedelta(days=days),
        max_devices=plan_def["maxDevices"],
        offline_grace_hours=72,
        features=dict(plan_def["features"]),
    )
    db.add(license)
    db.flush()
    return license


def create_license(
    db: Session,
    organization: Organization,
    *,
    plan: str,
    expires_in_days: int | None,
    max_devices: int | None,
    features: dict[str, Any] | None,
    settings: Settings,
    user_id: str | None = None,
) -> tuple[License, str]:
    if plan not in PLANS:
        raise LicenseError(f"Paket lisensi tidak dikenal: {plan}.")
    if expires_in_days is not None and expires_in_days <= 0:
        raise LicenseError("Masa berlaku harus lebih dari 0 hari.")
    plan_def = plan_definition(plan)
    key = generate_license_key()
    now = datetime.now(UTC)
    license = License(
        organization_id=organization.id,
        plan=plan,
        license_key_hash=hash_license_key(key, settings),
        status="pending",
        expires_at=now + timedelta(days=expires_in_days) if expires_in_days else None,
        max_devices=max_devices if max_devices is not None else plan_def["maxDevices"],
        offline_grace_hours=72,
        features={**plan_def["features"], **(features or {})},
    )
    db.add(license)
    db.flush()
    record_audit(
        db,
        action="license.created",
        organization_id=organization.id,
        user_id=user_id,
        entity_type="license",
        entity_id=license.id,
        details={"plan": plan, "expiresInDays": expires_in_days},
    )
    db.commit()
    db.refresh(license)
    return license, key


def activate_license(
    db: Session, organization: Organization, key: str, settings: Settings, user_id: str | None = None
) -> License:
    normalized = "".join(key.split()).upper()
    if not normalized:
        raise LicenseError("Kunci lisensi wajib diisi.")
    license = db.scalar(select(License).where(License.license_key_hash == hash_license_key(normalized, settings)))
    if license is None:
        raise LicenseError("Kunci lisensi tidak ditemukan.")
    if license.organization_id != organization.id:
        raise LicenseError("Kunci lisensi bukan untuk organisasi ini.")
    status = effective_status(license)
    if status in {"revoked", "suspended"}:
        raise LicenseError("Lisensi sudah dicabut atau ditangguhkan.")
    if status == "expired":
        raise LicenseError("Lisensi sudah kedaluwarsa.")
    if license.status == "pending":
        license.status = "active"
        organization.plan = license.plan
    supersede_other_licenses(db, organization.id, license.id)
    record_audit(
        db,
        action="license.activated",
        organization_id=organization.id,
        user_id=user_id,
        entity_type="license",
        entity_id=license.id,
        details={"plan": license.plan},
    )
    db.commit()
    db.refresh(license)
    return license


def enforce_limit(
    db: Session,
    organization: Organization,
    kind: str,
    settings: Settings,
    *,
    exclude_device_fingerprint: str | None = None,
    count: int = 1,
) -> None:
    """Block an action that would exceed the organization's plan limits.

    The local self-hosted workspace has no license and is never limited.
    """
    license = current_license(db, organization.id)
    if organization.plan == LOCAL_PLAN and license is None:
        return
    # Legacy header mode without a bearer token has no license enforcement.
    if license is None and not getattr(organization, "_request_authenticated", False):
        return
    summary = license_summary(db, organization, settings)
    if not summary["valid"]:
        raise LicenseLimitError(
            "Lisensi tidak aktif atau sudah kedaluwarsa. Aktifkan lisensi untuk melanjutkan."
        )
    usage = summary["usage"]
    if kind == "projects":
        limit = summary["maxProjects"]
        if limit is not None and usage["projects"] >= limit:
            raise LicenseLimitError(f"Batas proyek paket {summary['planLabel']} ({limit}) sudah tercapai.")
    elif kind == "renders":
        limit = summary["maxRendersPerMonth"]
        if limit is not None and usage["rendersThisMonth"] + max(1, count) > limit:
            raise LicenseLimitError(
                f"Batas render bulan ini untuk paket {summary['planLabel']} ({limit}) sudah tercapai."
            )
    elif kind == "devices":
        limit = summary["maxDevices"]
        if limit is None:
            return
        query = select(func.count()).select_from(Device).where(
            Device.organization_id == organization.id, Device.status != "revoked"
        )
        if exclude_device_fingerprint:
            query = query.where(Device.fingerprint != exclude_device_fingerprint)
        count = int(db.scalar(query) or 0)
        if count >= limit:
            raise LicenseLimitError(f"Batas perangkat paket {summary['planLabel']} ({limit}) sudah tercapai.")
    else:
        raise ValueError(f"Jenis batas tidak dikenal: {kind}")
