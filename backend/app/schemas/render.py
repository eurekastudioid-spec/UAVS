"""Pydantic contracts for Render Queue (PHASE 4)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RenderMode = Literal["L1", "L2", "L3", "L4"]


class RenderJobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str | None = Field(default=None, max_length=200)
    mode: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    deviceId: str | None = None


class RenderBatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str | None = Field(default=None, max_length=200)
    modes: list[RenderMode] = Field(
        default_factory=lambda: ["L1", "L2", "L3", "L4"], min_length=1, max_length=4
    )
    settings: dict[str, Any] = Field(default_factory=dict)
    deviceId: str | None = None


class RenderBatchResponse(BaseModel):
    id: str
    projectId: str
    name: str
    status: str
    totalJobs: int
    startedAt: datetime | None
    completedAt: datetime | None
    createdAt: datetime
    jobs: list[RenderJobResponse]


class RenderBatchListResponse(BaseModel):
    items: list[RenderBatchResponse]
    total: int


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