"""Audio Engine service (PHASE 2)."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from engine.audio import (
    AudioProbeError,
    analyze_loudness,
    crossfade_audio,
    fade_audio,
    generate_waveform,
    mix_audio,
    normalize_audio,
    probe_audio,
)
from engine.audio.ffmpeg import AudioEngineError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.projects import Asset, Project
from app.schemas.audio import (
    AudioAnalyzeResponse,
    AudioMetadataResponse,
    CacheEntryResponse,
    CacheInvalidateRequest,
    CacheListResponse,
    CrossfadeRequest,
    FadeRequest,
    LoudnessResponse,
    MixRequest,
    NormalizeRequest,
    NormalizeResponse,
    ProjectAudioNormalizeRequest,
    WaveformRequest,
    WaveformResponse,
)


class AudioServiceError(Exception):
    """Invalid audio request or processing failure."""


def _metadata_response(metadata) -> AudioMetadataResponse:
    return AudioMetadataResponse(
        path=metadata.path,
        filename=metadata.filename,
        durationSeconds=metadata.duration_seconds,
        sampleRate=metadata.sample_rate,
        channels=metadata.channels,
        codec=metadata.codec,
        bitrateKbps=metadata.bitrate_kbps,
        container=metadata.container,
        sizeBytes=metadata.size_bytes,
        sha256=metadata.sha256,
    )


def _loudness_response(loudness) -> LoudnessResponse:
    return LoudnessResponse(
        integratedLufs=loudness.integrated_lufs,
        loudnessRangeLu=loudness.loudness_range_lu,
        truePeakDbfs=loudness.true_peak_dbfs,
        thresholdLufs=loudness.threshold_lufs,
    )


def _waveform_response(waveform) -> WaveformResponse:
    return WaveformResponse(
        peaks=waveform.peaks,
        sampleRate=waveform.sample_rate,
        durationSeconds=waveform.duration_seconds,
        points=waveform.points,
    )


def _ffmpeg(settings: Settings) -> str | None:
    return settings.ffmpeg_path or None


def analyze_audio(
    path: str,
    settings: Settings,
    *,
    include_waveform: bool = False,
    waveform_points: int = 200,
) -> AudioAnalyzeResponse:
    try:
        metadata = probe_audio(path, ffmpeg=_ffmpeg(settings))
        loudness = analyze_loudness(path, ffmpeg=_ffmpeg(settings))
    except (AudioProbeError, AudioEngineError) as exc:
        raise AudioServiceError(str(exc)) from exc

    waveform = None
    if include_waveform:
        try:
            waveform = generate_waveform(
                path, points=waveform_points, ffmpeg=_ffmpeg(settings)
            )
        except (AudioProbeError, AudioEngineError) as exc:
            raise AudioServiceError(str(exc)) from exc

    return AudioAnalyzeResponse(
        metadata=_metadata_response(metadata),
        loudness=_loudness_response(loudness),
        waveform=_waveform_response(waveform) if waveform is not None else None,
    )


def generate_waveform_response(request: WaveformRequest, settings: Settings) -> WaveformResponse:
    try:
        waveform = generate_waveform(
            request.path,
            points=request.points,
            sample_rate=request.sampleRate,
            ffmpeg=_ffmpeg(settings),
        )
    except (AudioProbeError, AudioEngineError) as exc:
        raise AudioServiceError(str(exc)) from exc
    return _waveform_response(waveform)


def normalize_audio_request(request: NormalizeRequest, settings: Settings) -> NormalizeResponse:
    try:
        metadata = probe_audio(request.path, ffmpeg=_ffmpeg(settings))
    except (AudioProbeError, AudioEngineError) as exc:
        raise AudioServiceError(str(exc)) from exc

    settings.audio_cache_dir.mkdir(parents=True, exist_ok=True)
    params = {
        "targetLufs": request.targetLufs,
        "truePeak": request.truePeak,
        "lra": request.lra,
        "twoPass": request.twoPass,
    }

    cached = False
    if request.useCache:
        param_hash = hashlib.sha256(
            json.dumps(params, sort_keys=True).encode("utf-8")
        ).hexdigest()[:12]
        output_path = settings.audio_cache_dir / f"normalize-{metadata.sha256[:12]}-{param_hash}.wav"
        cached = output_path.is_file()
    else:
        output_path = settings.audio_cache_dir / f"normalize-{uuid.uuid4().hex}.wav"

    if not cached:
        try:
            normalize_audio(
                request.path,
                str(output_path),
                target_lufs=request.targetLufs,
                true_peak=request.truePeak,
                lra=request.lra,
                two_pass=request.twoPass,
                ffmpeg=_ffmpeg(settings),
            )
        except AudioEngineError as exc:
            raise AudioServiceError(str(exc)) from exc

    try:
        output_metadata = probe_audio(str(output_path), ffmpeg=_ffmpeg(settings))
        loudness = analyze_loudness(str(output_path), ffmpeg=_ffmpeg(settings))
    except (AudioProbeError, AudioEngineError) as exc:
        raise AudioServiceError(str(exc)) from exc

    return NormalizeResponse(
        input=_metadata_response(metadata),
        outputPath=str(Path(output_path).resolve()),
        targetLufs=request.targetLufs,
        truePeak=request.truePeak,
        lra=request.lra,
        twoPass=request.twoPass,
        cached=cached,
        cacheKey=None,
        output=_metadata_response(output_metadata),
        loudness=_loudness_response(loudness),
    )


def fade_audio_request(request: FadeRequest, settings: Settings) -> dict:
    try:
        probe_audio(request.path, ffmpeg=_ffmpeg(settings))
    except (AudioProbeError, AudioEngineError) as exc:
        raise AudioServiceError(str(exc)) from exc

    if request.outputPath:
        output_path = Path(request.outputPath)
    else:
        output_path = settings.audio_cache_dir / f"fade-{uuid.uuid4().hex}.wav"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        result = fade_audio(
            request.path,
            str(output_path),
            fade_in=request.fadeInSeconds,
            fade_out=request.fadeOutSeconds,
            ffmpeg=_ffmpeg(settings),
        )
    except AudioEngineError as exc:
        raise AudioServiceError(str(exc)) from exc
    return result


def crossfade_audio_request(request: CrossfadeRequest, settings: Settings) -> dict:
    if request.outputPath:
        output_path = Path(request.outputPath)
    else:
        output_path = settings.audio_cache_dir / f"crossfade-{uuid.uuid4().hex}.wav"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        result = crossfade_audio(
            request.paths,
            str(output_path),
            duration=request.durationSeconds,
            ffmpeg=_ffmpeg(settings),
        )
    except AudioEngineError as exc:
        raise AudioServiceError(str(exc)) from exc
    return result


def mix_audio_request(request: MixRequest, settings: Settings) -> dict:
    if request.outputPath:
        output_path = Path(request.outputPath)
    else:
        output_path = settings.audio_cache_dir / f"mix-{uuid.uuid4().hex}.wav"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        result = mix_audio(
            request.paths,
            str(output_path),
            ffmpeg=_ffmpeg(settings),
        )
    except AudioEngineError as exc:
        raise AudioServiceError(str(exc)) from exc
    return result


def _get_audio_asset(db: Session, project: Project, asset_id: str) -> Asset:
    asset = db.get(Asset, asset_id)
    if asset is None or asset.project_id != project.id or asset.kind != "audio":
        raise AudioServiceError("Aset audio tidak ditemukan.")
    return asset


def _asset_source_path(asset: Asset) -> Path:
    metadata = asset.metadata_ or {}
    for key in ("absolutePath", "absolute_path"):
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            candidate_path = Path(value).expanduser()
            if candidate_path.is_file():
                return candidate_path
    folder = metadata.get("sourceFolder") or metadata.get("source_folder")
    if isinstance(folder, str) and folder.strip():
        parts = asset.relative_path.split("/")
        if parts and parts[0] in {"audio", "visual"}:
            parts = parts[1:]
        return Path(folder).expanduser() / Path(*parts)
    parts = asset.relative_path.split("/")
    if parts and parts[0] in {"audio", "visual"}:
        parts = parts[1:]
    candidate = Path(*parts) if parts else Path(asset.relative_path)
    if candidate.is_absolute():
        return candidate
    raise AudioServiceError("Path sumber aset tidak tersimpan. Pindai ulang folder audio.")


def analyze_project_audio_asset(
    db: Session,
    project: Project,
    asset_id: str,
    settings: Settings,
    *,
    include_waveform: bool = False,
    waveform_points: int = 200,
) -> AudioAnalyzeResponse:
    asset = _get_audio_asset(db, project, asset_id)
    path = _asset_source_path(asset)
    result = analyze_audio(
        str(path),
        settings,
        include_waveform=include_waveform,
        waveform_points=waveform_points,
    )
    metadata = dict(asset.metadata_ or {})
    metadata["audioAnalysis"] = {
        "analyzedAt": datetime.now(UTC).isoformat(),
        "durationSeconds": result.metadata.durationSeconds,
        "loudness": result.loudness.model_dump(),
        "waveformPoints": result.waveform.points if result.waveform is not None else 0,
    }
    asset.metadata_ = metadata
    db.commit()
    return result


def normalize_project_audio_asset(
    db: Session,
    project: Project,
    asset_id: str,
    request: ProjectAudioNormalizeRequest,
    settings: Settings,
) -> NormalizeResponse:
    asset = _get_audio_asset(db, project, asset_id)
    path = _asset_source_path(asset)
    norm_request = NormalizeRequest(
        path=str(path),
        targetLufs=request.targetLufs,
        truePeak=request.truePeak,
        lra=request.lra,
        twoPass=request.twoPass,
        useCache=request.useCache,
    )
    result = normalize_audio_request(norm_request, settings)
    metadata = dict(asset.metadata_ or {})
    metadata["audioNormalization"] = {
        "normalizedAt": datetime.now(UTC).isoformat(),
        "targetLufs": request.targetLufs,
        "outputPath": result.outputPath,
        "cached": result.cached,
        "loudness": result.loudness.model_dump(),
    }
    asset.metadata_ = metadata
    db.commit()
    return result


def list_audio_cache(settings: Settings) -> CacheListResponse:
    settings.audio_cache_dir.mkdir(parents=True, exist_ok=True)
    # Remove the old manifest if it exists from previous versions.
    manifest = settings.audio_cache_dir / "manifest.json"
    manifest.unlink(missing_ok=True)

    items: list[CacheEntryResponse] = []
    for path in sorted(
        settings.audio_cache_dir.iterdir(), key=lambda item: item.stat().st_mtime, reverse=True
    ):
        if not path.is_file():
            continue
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).isoformat()
        items.append(
            CacheEntryResponse(
                key=path.name,
                sourcePath="",
                sourceSha256="",
                operation="normalize",
                params={},
                outputPath=str(path.resolve()),
                sizeBytes=path.stat().st_size,
                createdAt=modified,
            )
        )
    return CacheListResponse(items=items, total=len(items))


def invalidate_audio_cache(request: CacheInvalidateRequest, settings: Settings) -> int:
    settings.audio_cache_dir.mkdir(parents=True, exist_ok=True)
    if request.clearAll:
        removed = 0
        for path in settings.audio_cache_dir.iterdir():
            if path.is_file():
                path.unlink(missing_ok=True)
                removed += 1
        return removed
    if request.key:
        path = settings.audio_cache_dir / Path(request.key).name
        if path.is_file():
            path.unlink(missing_ok=True)
            return 1
        return 0
    raise AudioServiceError("Pilih key atau clearAll=true.")