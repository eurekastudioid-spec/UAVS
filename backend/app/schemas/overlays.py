"""Pydantic contracts for logo overlays (PHASE 11)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

OverlayPosition = Literal["top-left", "top-right", "bottom-left", "bottom-right", "center"]
OverlayName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]


class OverlayConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    position: OverlayPosition = "top-right"
    widthPercent: float = Field(default=15.0, ge=1.0, le=100.0)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    marginPercent: float = Field(default=2.0, ge=0.0, le=20.0)


class OverlayCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: OverlayName
    assetId: str = Field(min_length=1, max_length=36)
    enabled: bool = True
    config: OverlayConfig = Field(default_factory=OverlayConfig)


class OverlayUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: OverlayName | None = None
    assetId: str | None = Field(default=None, min_length=1, max_length=36)
    enabled: bool | None = None
    config: OverlayConfig | None = None


class OverlayResponse(BaseModel):
    id: str
    projectId: str
    name: str
    kind: str
    assetId: str | None
    enabled: bool
    config: OverlayConfig
    createdAt: datetime
    updatedAt: datetime


class OverlayListResponse(BaseModel):
    items: list[OverlayResponse]
    total: int
