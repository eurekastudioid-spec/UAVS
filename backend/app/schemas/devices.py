from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DeviceRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    fingerprint: str = Field(min_length=1, max_length=128)
    platform: str = "windows"
    appVersion: str | None = None


class DeviceResponse(BaseModel):
    id: str
    organizationId: str
    name: str
    fingerprint: str
    platform: str
    appVersion: str | None = None
    status: str
    lastSeenAt: datetime | None = None
    createdAt: datetime
    updatedAt: datetime


class DeviceRegisterResponse(BaseModel):
    device: DeviceResponse
    deviceToken: str


class DeviceHeartbeatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    appVersion: str | None = None


class DeviceCommandCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commandType: str = Field(min_length=1, max_length=80)
    payload: dict[str, Any] = Field(default_factory=dict)


class DeviceCommandResponse(BaseModel):
    id: str
    deviceId: str
    organizationId: str
    commandType: str
    payload: dict[str, Any]
    status: str
    progress: int
    log: str | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    createdAt: datetime
    updatedAt: datetime


class DeviceCommandResultRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    progress: int = 0
    log: str | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
