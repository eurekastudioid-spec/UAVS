"""Pydantic contracts for YouTube Agent (PHASE 7)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

PrivacyStatus = Literal["private", "unlisted", "public"]

UploadTitle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
UploadTag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
CategoryId = Annotated[str, StringConstraints(pattern=r"^\d{1,16}$")]


class YouTubeStatusResponse(BaseModel):
    oauthConfigured: bool
    redirectUri: str
    channelsCount: int


class OAuthStartResponse(BaseModel):
    authorizeUrl: str


class YouTubeChannelResponse(BaseModel):
    id: str
    googleChannelId: str
    title: str
    handle: str | None
    thumbnailUrl: str | None
    connectedAt: datetime | None
    lastSyncedAt: datetime | None
    uploadCount: int


class YouTubeChannelListResponse(BaseModel):
    items: list[YouTubeChannelResponse]
    total: int


class AnalyticsResponse(BaseModel):
    id: str
    channelId: str
    date: date
    videoId: str | None
    views: int | None
    watchTimeMinutes: float | None
    subscribersGained: int | None
    subscribersLost: int | None
    estimatedRevenueMicros: int | None
    rpmMicros: int | None
    impressions: int | None
    ctrPercent: float | None
    fetchedAt: datetime


class AnalyticsListResponse(BaseModel):
    items: list[AnalyticsResponse]
    total: int


class AnalyticsSyncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    days: int = Field(default=7, ge=1, le=365)


class AnalyticsSyncResponse(BaseModel):
    synced: int
    items: list[AnalyticsResponse]
    total: int


class UploadCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channelId: str = Field(min_length=1, max_length=64)
    renderJobId: str = Field(min_length=1, max_length=64)
    title: UploadTitle
    description: str = Field(default="", max_length=5000)
    tags: list[UploadTag] = Field(default_factory=list, max_length=30)
    categoryId: CategoryId = "22"
    privacyStatus: PrivacyStatus = "private"
    scheduledAt: datetime | None = None


class UploadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channelId: str | None = Field(default=None, min_length=1, max_length=64)
    renderJobId: str | None = Field(default=None, min_length=1, max_length=64)
    title: UploadTitle | None = None
    description: str | None = Field(default=None, max_length=5000)
    tags: list[UploadTag] | None = Field(default=None, max_length=30)
    categoryId: CategoryId | None = None
    privacyStatus: PrivacyStatus | None = None
    scheduledAt: datetime | None = None


class UploadResponse(BaseModel):
    id: str
    projectId: str | None
    channelId: str
    channelTitle: str
    renderJobId: str | None
    youtubeVideoId: str | None
    title: str
    description: str
    tags: list[str]
    categoryId: str | None
    privacyStatus: str
    scheduledAt: datetime | None
    status: str
    error: str | None
    uploadedAt: datetime | None
    createdAt: datetime
    updatedAt: datetime


class UploadListResponse(BaseModel):
    items: list[UploadResponse]
    total: int

