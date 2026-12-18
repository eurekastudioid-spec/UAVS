"""Superadmin endpoints: overview, organizations, users, licenses, devices, audit logs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_superadmin
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.identity import AuditLog, Device, License, Membership, Organization, User
from app.models.projects import Project
from app.models.render import RenderJob
from app.schemas.admin import (
    AdminAuditLogResponse,
    AdminDeviceResponse,
    AdminLicenseCreateRequest,
    AdminLicenseCreateResponse,
    AdminLicenseResponse,
    AdminLicenseUpdateRequest,
    AdminOrganizationResponse,
    AdminOverviewResponse,
    AdminUserOrganization,
    AdminUserResponse,
    AdminUserUpdateRequest,
)
from app.services import licenses

router = APIRouter(prefix="/admin", tags=["admin"])

_ALLOWED_LICENSE_STATUS_UPDATES = {"active", "suspended", "revoked"}


def _license_response(license: License, organization_name: str) -> AdminLicenseResponse:
    return AdminLicenseResponse(
        id=license.id,
        organizationId=license.organization_id,
        organizationName=organization_name,
        plan=license.plan,
        status=licenses.effective_status(license),
        expiresAt=licenses._as_utc(license.expires_at),
        trialEndsAt=licenses._as_utc(license.trial_ends_at),
        maxDevices=license.max_devices,
        offlineGraceHours=license.offline_grace_hours,
        features=license.features or {},
        createdAt=license.created_at,
    )


@router.get("/overview", response_model=AdminOverviewResponse, summary="Ringkasan data")
def overview(db: Session = Depends(get_db), _admin: User = Depends(get_superadmin)) -> AdminOverviewResponse:
    def count(model) -> int:  # type: ignore[no-untyped-def]
        return int(db.scalar(select(func.count()).select_from(model)) or 0)

    active_licenses = 0
    for license in db.scalars(select(License)).all():
        if licenses.is_valid_status(licenses.effective_status(license)):
            active_licenses += 1
    return AdminOverviewResponse(
        users=count(User),
        organizations=count(Organization),
        devices=count(Device),
        activeLicenses=active_licenses,
        projects=count(Project),
        renders=count(RenderJob),
    )


@router.get("/organizations", response_model=list[AdminOrganizationResponse])
def list_organizations(
    db: Session = Depends(get_db), _admin: User = Depends(get_superadmin)
) -> list[AdminOrganizationResponse]:
    rows: list[AdminOrganizationResponse] = []
    for organization in db.scalars(select(Organization).order_by(Organization.created_at.desc())).all():
        user_count = int(
            db.scalar(
                select(func.count()).select_from(Membership).where(Membership.organization_id == organization.id)
            )
            or 0
        )
        project_count = int(
            db.scalar(
                select(func.count()).select_from(Project).where(Project.organization_id == organization.id)
            )
            or 0
        )
        device_count = int(
            db.scalar(
                select(func.count())
                .select_from(Device)
                .where(Device.organization_id == organization.id, Device.status != "revoked")
            )
            or 0
        )
        license = licenses.current_license(db, organization.id)
        rows.append(
            AdminOrganizationResponse(
                id=organization.id,
                name=organization.name,
                slug=organization.slug,
                plan=organization.plan,
                createdAt=organization.created_at,
                userCount=user_count,
                projectCount=project_count,
                deviceCount=device_count,
                licensePlan=license.plan if license else None,
                licenseStatus=licenses.effective_status(license) if license else None,
            )
        )
    return rows


@router.get("/users", response_model=list[AdminUserResponse])
def list_users(
    db: Session = Depends(get_db), _admin: User = Depends(get_superadmin)
) -> list[AdminUserResponse]:
    rows: list[AdminUserResponse] = []
    for user in db.scalars(select(User).order_by(User.created_at.desc())).all():
        memberships = db.execute(
            select(Organization.id, Organization.name, Membership.role)
            .join(Membership, Membership.organization_id == Organization.id)
            .where(Membership.user_id == user.id)
        ).all()
        rows.append(
            AdminUserResponse(
                id=user.id,
                email=user.email,
                displayName=user.display_name,
                isActive=user.is_active,
                isSuperadmin=user.is_superadmin,
                createdAt=user.created_at,
                organizations=[
                    AdminUserOrganization(id=org_id, name=org_name, role=role)
                    for org_id, org_name, role in memberships
                ],
            )
        )
    return rows


@router.patch("/users/{user_id}", response_model=AdminUserResponse, summary="Aktifkan atau nonaktifkan pengguna")
def update_user(
    user_id: str,
    payload: AdminUserUpdateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_superadmin),
) -> AdminUserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pengguna tidak ditemukan.")
    if user.id == admin.id and not payload.isActive:
        raise HTTPException(status_code=400, detail="Tidak dapat menonaktifkan akun sendiri.")
    user.is_active = payload.isActive
    licenses.record_audit(
        db,
        action="admin.user.updated",
        user_id=admin.id,
        entity_type="user",
        entity_id=user.id,
        details={"isActive": payload.isActive},
    )
    db.commit()
    db.refresh(user)
    memberships = db.execute(
        select(Organization.id, Organization.name, Membership.role)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id)
    ).all()
    return AdminUserResponse(
        id=user.id,
        email=user.email,
        displayName=user.display_name,
        isActive=user.is_active,
        isSuperadmin=user.is_superadmin,
        createdAt=user.created_at,
        organizations=[
            AdminUserOrganization(id=org_id, name=org_name, role=role)
            for org_id, org_name, role in memberships
        ],
    )


@router.get("/licenses", response_model=list[AdminLicenseResponse])
def list_licenses(
    db: Session = Depends(get_db), _admin: User = Depends(get_superadmin)
) -> list[AdminLicenseResponse]:
    rows: list[AdminLicenseResponse] = []
    for license in db.scalars(select(License).order_by(License.created_at.desc())).all():
        organization = db.get(Organization, license.organization_id)
        rows.append(_license_response(license, organization.name if organization else "-"))
    return rows


@router.post(
    "/licenses",
    response_model=AdminLicenseCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Terbitkan kunci lisensi baru",
)
def create_license(
    payload: AdminLicenseCreateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_superadmin),
    settings: Settings = Depends(get_settings),
) -> AdminLicenseCreateResponse:
    organization = db.get(Organization, payload.organizationId)
    if organization is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisasi tidak ditemukan.")
    try:
        license, key = licenses.create_license(
            db,
            organization,
            plan=payload.plan,
            expires_in_days=payload.expiresInDays,
            max_devices=payload.maxDevices,
            features=payload.features,
            settings=settings,
            user_id=admin.id,
        )
    except licenses.LicenseError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return AdminLicenseCreateResponse(
        license=_license_response(license, organization.name), licenseKey=key
    )


@router.patch("/licenses/{license_id}", response_model=AdminLicenseResponse, summary="Ubah status atau masa lisensi")
def update_license(
    license_id: str,
    payload: AdminLicenseUpdateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_superadmin),
) -> AdminLicenseResponse:
    license = db.get(License, license_id)
    if license is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lisensi tidak ditemukan.")
    if payload.status is not None:
        if payload.status not in _ALLOWED_LICENSE_STATUS_UPDATES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Status lisensi harus active, suspended, atau revoked.",
            )
        license.status = payload.status
        if payload.status == "active":
            organization = db.get(Organization, license.organization_id)
            if organization is not None:
                organization.plan = license.plan
            licenses.supersede_other_licenses(db, license.organization_id, license.id)
    if payload.expiresInDays is not None:
        license.expires_at = datetime.now(UTC) + timedelta(days=payload.expiresInDays)
        license.trial_ends_at = None
    if payload.maxDevices is not None:
        license.max_devices = payload.maxDevices
    if payload.features is not None:
        license.features = payload.features
    licenses.record_audit(
        db,
        action="admin.license.updated",
        organization_id=license.organization_id,
        user_id=admin.id,
        entity_type="license",
        entity_id=license.id,
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    db.refresh(license)
    organization = db.get(Organization, license.organization_id)
    return _license_response(license, organization.name if organization else "-")


@router.get("/devices", response_model=list[AdminDeviceResponse])
def list_devices(
    db: Session = Depends(get_db), _admin: User = Depends(get_superadmin)
) -> list[AdminDeviceResponse]:
    rows: list[AdminDeviceResponse] = []
    for device in db.scalars(select(Device).order_by(Device.created_at.desc())).all():
        organization = db.get(Organization, device.organization_id)
        rows.append(
            AdminDeviceResponse(
                id=device.id,
                organizationId=device.organization_id,
                organizationName=organization.name if organization else "-",
                name=device.name,
                platform=device.platform,
                appVersion=device.app_version,
                status=device.status,
                lastSeenAt=device.last_seen_at,
                createdAt=device.created_at,
            )
        )
    return rows


@router.get("/audit-logs", response_model=list[AdminAuditLogResponse])
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _admin: User = Depends(get_superadmin),
) -> list[AdminAuditLogResponse]:
    logs = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [
        AdminAuditLogResponse(
            id=log.id,
            organizationId=log.organization_id,
            userId=log.user_id,
            action=log.action,
            entityType=log.entity_type,
            entityId=log.entity_id,
            details=log.details or {},
            createdAt=log.created_at,
        )
        for log in logs
    ]
