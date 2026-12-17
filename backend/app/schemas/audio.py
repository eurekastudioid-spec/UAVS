"""Pydantic contracts for the Audio Engine (PHASE 2)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AudioMetadataResponse(BaseModel):
    path: str
    filename: str
    durationSeconds: float | None
    sampleRate: int | None
    channels: int | None
    codec: str | None
    bitrateKbps: float | None
    container: str | None
    sizeBytes: int
    sha256: str


class LoudnessResponse(BaseModel):
    integratedLufs: float | None
    loudnessRangeLu: float | None
    truePeakDbfs: float | None
    thresholdLufs: float | None


class WaveformResponse(BaseModel):
    peaks: list[float]
    sampleRate: int
    durationSeconds: float | None
    points: int


class AudioAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=4096)
    includeWaveform: bool = False
    waveformPoints: int = Field(default=200, ge=1, le=4096)


class ProjectAudioAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    assetId: str = Field(min_length=1, max_length=64)
    includeWaveform: bool = False
    waveformPoints: int = Field(default=200, ge=1, le=4096)


class AudioAnalyzeResponse(BaseModel):
    metadata: AudioMetadataResponse
    loudness: LoudnessResponse
    waveform: WaveformResponse | None = None


class WaveformRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=4096)
    points: int = Field(default=200, ge=1, le=4096)
    sampleRate: int = Field(default=8000, ge=1000, le=48000)


class NormalizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=4096)
    targetLufs: float = Field(default=-16.0, ge=-70.0, le=0.0)
    truePeak: float = Field(default=-1.5, ge=-10.0, le=0.0)
    lra: float = Field(default=11.0, ge=1.0, le=50.0)
    twoPass: bool = True
    useCache: bool = True


class ProjectAudioNormalizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    assetId: str = Field(min_length=1, max_length=64)
    targetLufs: float = Field(default=-16.0, ge=-70.0, le=0.0)
    truePeak: float = Field(default=-1.5, ge=-10.0, le=0.0)
    lra: float = Field(default=11.0, ge=1.0, le=50.0)
    twoPass: bool = True
    useCache: bool = True


class NormalizeResponse(BaseModel):
    input: AudioMetadataResponse
    outputPath: str
    targetLufs: float
    truePeak: float
    lra: float
    twoPass: bool
    cached: bool
    cacheKey: str | None
    output: AudioMetadataResponse
    loudness: LoudnessResponse


class FadeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=4096)
    outputPath: str | None = Field(default=None, max_length=4096)
    fadeInSeconds: float = Field(default=0.0, ge=0.0, le=600.0)
    fadeOutSeconds: float = Field(default=0.0, ge=0.0, le=600.0)


class CrossfadeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    paths: list[str] = Field(min_length=2, max_length=32)
    outputPath: str | None = Field(default=None, max_length=4096)
    durationSeconds: float = Field(default=1.0, gt=0.0, le=30.0)


class MixRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    paths: list[str] = Field(min_length=2, max_length=32)
    outputPath: str | None = Field(default=None, max_length=4096)


class CacheEntryResponse(BaseModel):
    key: str
    sourcePath: str
    sourceSha256: str
    operation: str
    params: dict[str, Any]
    outputPath: str
    sizeBytes: int
    createdAt: str


class CacheListResponse(BaseModel):
    items: list[CacheEntryResponse]
    total: int


class CacheInvalidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    key: str | None = Field(default=None, min_length=1, max_length=128)
    sourcePath: str | None = Field(default=None, min_length=1, max_length=4096)
    clearAll: bool = False