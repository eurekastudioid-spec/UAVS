"""Pydantic contracts for Render Queue (PHASE 4)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RenderJobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str | None = Field(default=None, max_length=200)
    mode: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    deviceId: str | None = None


class RenderJobDispatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    deviceId: str


class RenderJobResponse(BaseModel):
    id: str
    projectId: str
    batchId: str | None
    mode: str
    status: str
    progress: float
    attempts: int
    maxAttempts: int
    settings: dict[str, Any]
    outputPath: str | None
    error: str | None
    createdAt: datetime
    startedAt: datetime | None
    completedAt: datetime | None


class RenderJobListResponse(BaseModel):
    items: list[RenderJobResponse]
    total: int


class RenderLogResponse(BaseModel):
    id: str
    level: str
    message: str
    createdAt: datetime


class RenderLogListResponse(BaseModel):
    items: list[RenderLogResponse]
    total: int