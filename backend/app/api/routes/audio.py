"""Audio Engine endpoints (PHASE 2)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.identity import Organization
from app.schemas.audio import (
    AudioAnalyzeRequest,
    AudioAnalyzeResponse,
    CacheInvalidateRequest,
    CacheListResponse,
    CrossfadeRequest,
    FadeRequest,
    MixRequest,
    NormalizeRequest,
    NormalizeResponse,
    ProjectAudioAnalyzeRequest,
    ProjectAudioNormalizeRequest,
    WaveformRequest,
    WaveformResponse,
)
from app.services import audio as service
from app.services import projects as project_service

router = APIRouter(prefix="/audio", tags=["audio"])
project_router = APIRouter(prefix="/projects/{project_id}/audio", tags=["audio"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _load_project(db: Session, organization: Organization, project_id: str):
    try:
        return project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Proyek tidak ditemukan."
        ) from exc


def _service_error(exc: service.AudioServiceError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/analyze", response_model=AudioAnalyzeResponse, summary="Analisis metadata dan loudness audio")
def analyze_audio(
    payload: AudioAnalyzeRequest,
    settings: AppSettings,
) -> AudioAnalyzeResponse:
    try:
        return service.analyze_audio(
            payload.path,
            settings,
            include_waveform=payload.includeWaveform,
            waveform_points=payload.waveformPoints,
        )
    except service.AudioServiceError as exc:
        raise _service_error(exc) from exc


@router.post("/waveform", response_model=WaveformResponse, summary="Buat waveform audio")
def waveform(payload: WaveformRequest, settings: AppSettings) -> WaveformResponse:
    try:
        return service.generate_waveform_response(payload, settings)
    except service.AudioServiceError as exc:
        raise _service_error(exc) from exc


@router.post("/normalize", response_model=NormalizeResponse, summary="Normalisasi loudness EBU R128")
def normalize(payload: NormalizeRequest, settings: AppSettings) -> NormalizeResponse:
    try:
        return service.normalize_audio_request(payload, settings)
    except service.AudioServiceError as exc:
        raise _service_error(exc) from exc


@router.post("/fade", summary="Terapkan fade-in dan fade-out")
def fade(payload: FadeRequest, settings: AppSettings) -> dict:
    try:
        return service.fade_audio_request(payload, settings)
    except service.AudioServiceError as exc:
        raise _service_error(exc) from exc


@router.post("/crossfade", summary="Crossfade beberapa file audio")
def crossfade(payload: CrossfadeRequest, settings: AppSettings) -> dict:
    try:
        return service.crossfade_audio_request(payload, settings)
    except service.AudioServiceError as exc:
        raise _service_error(exc) from exc


@router.post("/mix", summary="Mix beberapa file audio")
def mix(payload: MixRequest, settings: AppSettings) -> dict:
    try:
        return service.mix_audio_request(payload, settings)
    except service.AudioServiceError as exc:
        raise _service_error(exc) from exc


@router.get("/cache", response_model=CacheListResponse, summary="Daftar cache audio")
def list_cache(settings: AppSettings) -> CacheListResponse:
    return service.list_audio_cache(settings)


@router.delete("/cache", response_model=dict, summary="Invalidasi cache audio")
def invalidate_cache(payload: CacheInvalidateRequest, settings: AppSettings) -> dict:
    try:
        removed = service.invalidate_audio_cache(payload, settings)
    except service.AudioServiceError as exc:
        raise _service_error(exc) from exc
    return {"removed": removed}


@project_router.post("/analyze", response_model=AudioAnalyzeResponse, summary="Analisis aset audio proyek")
def analyze_project_audio(
    project_id: str,
    payload: ProjectAudioAnalyzeRequest,
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> AudioAnalyzeResponse:
    project = _load_project(db, organization, project_id)
    try:
        return service.analyze_project_audio_asset(
            db,
            project,
            payload.assetId,
            settings,
            include_waveform=payload.includeWaveform,
            waveform_points=payload.waveformPoints,
        )
    except service.AudioServiceError as exc:
        raise _service_error(exc) from exc


@project_router.post("/normalize", response_model=NormalizeResponse, summary="Normalisasi aset audio proyek")
def normalize_project_audio(
    project_id: str,
    payload: ProjectAudioNormalizeRequest,
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> NormalizeResponse:
    project = _load_project(db, organization, project_id)
    try:
        return service.normalize_project_audio_asset(
            db, project, payload.assetId, payload, settings
        )
    except service.AudioServiceError as exc:
        raise _service_error(exc) from exc