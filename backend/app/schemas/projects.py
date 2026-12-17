"""Pydantic contracts for projects, versioned configuration, export/import, and presets.

Field names use camelCase to match ``@satset/project-schema`` (Zod) exactly, so the
same JSON document is validated on the client and on the server.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CURRENT_PROJECT_SCHEMA_VERSION = 1
EXPORT_FORMAT = "satset-studio.project"
EXPORT_FORMAT_VERSION = 1

LogicMode = Literal["L1", "L2", "L3", "L4"]
Resolution = Literal["720p", "1080p", "1440p", "2160p"]
FrameRate = Literal[24, 25, 30, 50, 60]
ProjectStatus = Literal["draft", "active", "archived"]


def as_utc(value: datetime) -> datetime:
    """Attach UTC to naive timestamps (SQLite stores UTC without an offset)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class ProjectFolders(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    visual: str = ""
    audio: str = ""
    output: str = ""


class ProjectRender(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    resolution: Resolution = "1080p"
    fps: FrameRate = 30
    videoCodec: Literal["h264", "h265"] = "h264"
    audioCodec: Literal["aac"] = "aac"
    encoder: Literal["auto", "cpu", "nvenc", "qsv", "amf"] = "auto"
    rateControl: Literal["vbr", "cbr"] = "vbr"
    bitrateKbps: int = Field(default=10_000, ge=500, le=200_000)
    audioBitrateKbps: int = Field(default=192, ge=64, le=512)


class ProjectPlaylist(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    mode: LogicMode = "L1"
    shuffle: bool = False
    pinTopThree: bool = False
    allowDuplicates: bool = False
    targetDurationSeconds: int | None = Field(default=None, gt=0)
    randomSeed: int | None = None


class ProjectConfig(BaseModel):
    """The versioned project configuration (schemaVersion = 1)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    schemaVersion: Literal[CURRENT_PROJECT_SCHEMA_VERSION]
    name: str = Field(min_length=1, max_length=200)
    folders: ProjectFolders = Field(default_factory=ProjectFolders)
    render: ProjectRender = Field(default_factory=ProjectRender)
    playlist: ProjectPlaylist = Field(default_factory=ProjectPlaylist)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Nama proyek tidak boleh kosong.")
        return stripped


def default_project_config(name: str) -> ProjectConfig:
    return ProjectConfig(schemaVersion=CURRENT_PROJECT_SCHEMA_VERSION, name=name.strip())


def clean_description(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    status: ProjectStatus = "draft"
    config: ProjectConfig | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Nama proyek tidak boleh kosong.")
        return stripped


class ProjectUpdate(BaseModel):
    """Partial metadata update. Only fields present in the request are applied."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    status: ProjectStatus | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Nama proyek tidak boleh kosong.")
        return stripped


class AssetCounts(BaseModel):
    audioAssetCount: int = 0
    visualAssetCount: int = 0
    invalidAssetCount: int = 0


class ProjectSummary(BaseModel):
    id: str
    name: str
    description: str | None
    status: ProjectStatus
    schemaVersion: int
    currentConfigVersion: int
    counts: AssetCounts
    createdAt: datetime
    updatedAt: datetime


class ProjectDetail(ProjectSummary):
    config: ProjectConfig
    configUpdatedAt: datetime | None = None


class ProjectListResponse(BaseModel):
    items: list[ProjectSummary]
    total: int


class ConfigVersionSummary(BaseModel):
    version: int
    schemaVersion: int
    name: str
    mode: LogicMode
    resolution: Resolution
    fps: int
    videoCodec: str
    createdAt: datetime
    isCurrent: bool


class ConfigVersionDetail(BaseModel):
    version: int
    schemaVersion: int
    config: ProjectConfig
    createdAt: datetime
    isCurrent: bool


class ConfigHistoryResponse(BaseModel):
    items: list[ConfigVersionSummary]
    total: int


class ExportProject(BaseModel):
    name: str
    description: str | None = None
    status: ProjectStatus = "draft"
    config: ProjectConfig


class ProjectExport(BaseModel):
    format: Literal["satset-studio.project"] = EXPORT_FORMAT
    formatVersion: Literal[1] = EXPORT_FORMAT_VERSION
    exportedAt: datetime
    generator: str
    project: ExportProject


class ImportProject(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    description: str | None = None
    status: ProjectStatus = "draft"
    config: ProjectConfig


class ProjectImportRequest(BaseModel):
    """Accepts the exact JSON document produced by the export endpoint."""

    model_config = ConfigDict(extra="ignore")

    format: Literal["satset-studio.project"]
    formatVersion: Literal[1]
    project: ImportProject


class PresetPayload(BaseModel):
    """Settings a preset can apply. Folder paths stay specific to each project."""

    model_config = ConfigDict(extra="forbid", strict=True)

    render: ProjectRender = Field(default_factory=ProjectRender)
    playlist: ProjectPlaylist = Field(default_factory=ProjectPlaylist)


class PresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    config: PresetPayload

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Nama preset tidak boleh kosong.")
        return stripped


class PresetResponse(BaseModel):
    id: str
    name: str
    kind: str
    schemaVersion: int
    isBuiltin: bool
    config: PresetPayload
    createdAt: datetime
    updatedAt: datetime


class PresetListResponse(BaseModel):
    items: list[PresetResponse]
    total: int
