"""Pydantic contracts for Timeline Editor (PHASE 6)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TrackName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]


class TimelineTrackUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: TrackName | None = None
    locked: bool | None = None
    visible: bool | None = None


class TimelineClipUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    startSeconds: float | None = Field(default=None, ge=0)
    durationSeconds: float | None = Field(default=None, gt=0)
    inPointSeconds: float | None = Field(default=None, ge=0)


class TimelineClipSplit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    atSeconds: float = Field(gt=0)
