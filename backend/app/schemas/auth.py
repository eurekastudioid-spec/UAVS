from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AuthRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)
    displayName: str = Field(min_length=1, max_length=160)
    organizationName: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        cleaned = value.strip()
        local, _, domain = cleaned.partition("@")
        if not local or not domain or "." not in domain or " " in cleaned:
            raise ValueError("Format email tidak valid.")
        return cleaned


class AuthLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: str
    email: str
    displayName: str
    isActive: bool
    isSuperadmin: bool
    createdAt: datetime


class OrganizationResponse(BaseModel):
    id: str
    name: str
    slug: str
    plan: str
    role: str


class LicenseUsageResponse(BaseModel):
    projects: int
    devices: int
    rendersThisMonth: int


class LicenseSummaryResponse(BaseModel):
    plan: str
    planLabel: str
    status: str
    valid: bool
    isLocal: bool = False
    licenseId: str | None = None
    trialEndsAt: datetime | None = None
    expiresAt: datetime | None = None
    offlineGraceHours: int = 72
    maxDevices: int | None = None
    maxProjects: int | None = None
    maxRendersPerMonth: int | None = None
    features: dict[str, Any] = Field(default_factory=dict)
    usage: LicenseUsageResponse


class AuthResponse(BaseModel):
    token: str
    tokenType: str = "bearer"
    expiresInSeconds: int
    user: UserResponse
    organization: OrganizationResponse
    organizations: list[OrganizationResponse]
    license: LicenseSummaryResponse


class AuthMeResponse(BaseModel):
    user: UserResponse
    organization: OrganizationResponse
    organizations: list[OrganizationResponse]
    license: LicenseSummaryResponse


class LicenseActivateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    licenseKey: str = Field(min_length=8, max_length=128)


class LicensePlanResponse(BaseModel):
    plan: str
    label: str
    maxDevices: int | None = None
    maxProjects: int | None = None
    maxRendersPerMonth: int | None = None
    features: dict[str, Any] = Field(default_factory=dict)


class DeviceLicenseResponse(BaseModel):
    valid: bool
    plan: str
    status: str
    expiresAt: datetime | None = None
    trialEndsAt: datetime | None = None
    offlineGraceHours: int = 72
    offlineValidUntil: datetime | None = None
    features: dict[str, Any] = Field(default_factory=dict)
