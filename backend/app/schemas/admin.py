from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AdminOverviewResponse(BaseModel):
    users: int
    organizations: int
    devices: int
    activeLicenses: int
    projects: int
    renders: int


class AdminOrganizationResponse(BaseModel):
    id: str
    name: str
    slug: str
    plan: str
    createdAt: datetime
    userCount: int
    projectCount: int
    deviceCount: int
    licensePlan: str | None = None
    licenseStatus: str | None = None


class AdminUserOrganization(BaseModel):
    id: str
    name: str
    role: str


class AdminUserResponse(BaseModel):
    id: str
    email: str
    displayName: str
    isActive: bool
    isSuperadmin: bool
    createdAt: datetime
    organizations: list[AdminUserOrganization]


class AdminUserUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    isActive: bool


class AdminLicenseResponse(BaseModel):
    id: str
    organizationId: str
    organizationName: str
    plan: str
    status: str
    expiresAt: datetime | None = None
    trialEndsAt: datetime | None = None
    maxDevices: int
    offlineGraceHours: int
    features: dict[str, Any] = Field(default_factory=dict)
    createdAt: datetime


class AdminLicenseCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organizationId: str
    plan: str
    expiresInDays: int | None = Field(default=None, ge=1, le=3650)
    maxDevices: int | None = Field(default=None, ge=1, le=1000)
    features: dict[str, Any] | None = None


class AdminLicenseCreateResponse(BaseModel):
    license: AdminLicenseResponse
    licenseKey: str


class AdminLicenseUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str | None = None
    expiresInDays: int | None = Field(default=None, ge=1, le=3650)
    maxDevices: int | None = Field(default=None, ge=1, le=1000)
    features: dict[str, Any] | None = None


class AdminDeviceResponse(BaseModel):
    id: str
    organizationId: str
    organizationName: str
    name: str
    platform: str
    appVersion: str | None = None
    status: str
    lastSeenAt: datetime | None = None
    createdAt: datetime


class AdminAuditLogResponse(BaseModel):
    id: str
    organizationId: str | None = None
    userId: str | None = None
    action: str
    entityType: str | None = None
    entityId: str | None = None
    details: dict[str, Any]
    createdAt: datetime
