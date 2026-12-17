"""Pydantic contracts for Lyrics & Karaoke (PHASE 6)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

LyricsSourceType = Literal["lrc", "srt", "txt"]
LyricsTitle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]
LyricsSegmentText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class LyricsCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    title: LyricsTitle
    sourceType: LyricsSourceType = "lrc"
    language: str | None = Field(default=None, max_length=16)
    rawText: str = Field(default="", max_length=200_000)


class LyricsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    title: LyricsTitle | None = None
    language: str | None = Field(default=None, max_length=16)


class LyricsSegmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    startMs: int = Field(ge=0)
    endMs: int = Field(ge=0)
    text: LyricsSegmentText
    words: list[dict[str, Any]] = Field(default_factory=list)


class LyricsSegmentsReplace(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    segments: list[LyricsSegmentInput] = Field(max_length=2000)


class LyricsSegmentResponse(BaseModel):
    id: str
    position: int
    startMs: int
    endMs: int
    text: str
    words: list[dict[str, Any]]


class LyricsResponse(BaseModel):
    id: str
    projectId: str
    title: str
    sourceType: LyricsSourceType
    language: str | None
    rawText: str | None
    segments: list[LyricsSegmentResponse]
    createdAt: datetime
    updatedAt: datetime


class LyricsListResponse(BaseModel):
    items: list[LyricsResponse]
    total: int
