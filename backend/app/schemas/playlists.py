"""Pydantic contracts for Playlist Manager and Timeline Planner (PHASE 3)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

LogicMode = Literal["L1", "L2", "L3", "L4"]


class PlaylistSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    shuffle: bool = False
    pinTopThree: bool = False
    allowDuplicates: bool = False
    randomSeed: int | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class PlaylistCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(min_length=1, max_length=200)
    mode: LogicMode = "L1"
    targetDurationSeconds: float | None = Field(default=None, gt=0)
    settings: PlaylistSettings = Field(default_factory=PlaylistSettings)


class PlaylistUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str | None = Field(default=None, min_length=1, max_length=200)
    mode: LogicMode | None = None
    targetDurationSeconds: float | None = Field(default=None, gt=0)
    settings: PlaylistSettings | None = None


class PlaylistTrackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    assetId: str = Field(min_length=1, max_length=64)
    position: int | None = Field(default=None, ge=0)
    pinned: bool = False
    settings: dict[str, Any] = Field(default_factory=dict)


class PlaylistTrackUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    position: int | None = Field(default=None, ge=0)
    pinned: bool | None = None
    settings: dict[str, Any] | None = None


class VisualAssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    assetId: str = Field(min_length=1, max_length=64)
    playlistId: str | None = None
    playlistTrackId: str | None = None
    orderIndex: int = Field(default=0, ge=0)
    loopEnabled: bool = True
    startSeconds: float | None = Field(default=None, ge=0)
    endSeconds: float | None = Field(default=None, ge=0)
    config: dict[str, Any] = Field(default_factory=dict)


class TimelinePlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    playlistId: str = Field(min_length=1, max_length=64)
    mode: LogicMode | None = None


class PlaylistTrackResponse(BaseModel):
    id: str
    playlistId: str
    assetId: str
    filename: str
    durationSeconds: float | None
    position: int
    pinned: bool
    settings: dict[str, Any]


class PlaylistResponse(BaseModel):
    id: str
    projectId: str
    name: str
    mode: LogicMode
    targetDurationSeconds: float | None
    settings: dict[str, Any]
    trackCount: int
    totalDurationSeconds: float
    createdAt: datetime
    updatedAt: datetime


class VisualAssignmentResponse(BaseModel):
    id: str
    projectId: str
    playlistId: str | None
    playlistTrackId: str | None
    assetId: str
    orderIndex: int
    loopEnabled: bool
    startSeconds: float | None
    endSeconds: float | None
    config: dict[str, Any]


class PlaylistListResponse(BaseModel):
    items: list[PlaylistResponse]
    total: int


class PlaylistTrackListResponse(BaseModel):
    items: list[PlaylistTrackResponse]
    total: int


class VisualAssignmentListResponse(BaseModel):
    items: list[VisualAssignmentResponse]
    total: int


class TimelineClipResponse(BaseModel):
    id: str
    trackId: str
    assetId: str | None
    position: int
    startSeconds: float
    durationSeconds: float
    inPointSeconds: float
    sourceDurationSeconds: float | None
    label: str | None
    payload: dict[str, Any]


class TimelineTrackResponse(BaseModel):
    id: str
    kind: str
    name: str
    position: int
    locked: bool
    visible: bool
    settings: dict[str, Any]
    clips: list[TimelineClipResponse]


class TimelineResponse(BaseModel):
    tracks: list[TimelineTrackResponse]
    totalDurationSeconds: float
    clipCount: int