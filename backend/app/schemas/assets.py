"""Pydantic contracts for scanned assets."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

AssetKind = Literal["visual", "audio"]


class AssetScanRequest(BaseModel):
    folder: str = Field(min_length=1, max_length=1024)
    kind: AssetKind

    @field_validator("folder")
    @classmethod
    def _strip_folder(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Folder belum diisi.")
        return stripped


class AssetResponse(BaseModel):
    id: str
    projectId: str
    kind: AssetKind
    filename: str
    relativePath: str
    sizeBytes: int
    durationSeconds: float | None
    sha256: str | None
    metadata: dict[str, Any]
    isValid: bool
    validationError: str | None
    hasThumbnail: bool
    createdAt: datetime
    updatedAt: datetime


class AssetListResponse(BaseModel):
    items: list[AssetResponse]
    total: int


class AssetScanResponse(BaseModel):
    folder: str
    kind: AssetKind
    scanned: int
    added: int
    updated: int
    removed: int
    invalid: int
    skippedFiles: int
    assets: list[AssetResponse]
