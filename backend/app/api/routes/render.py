"""Render Queue endpoints (PHASE 4)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.identity import Organization
from app.models.projects import Project
from app.schemas.render import (
    RenderBatchCreate,
    RenderBatchListResponse,
    RenderBatchResponse,
    RenderJobCreate,
    RenderJobDispatchRequest,
    RenderJobListResponse,
    RenderJobResponse,
    RenderLogListResponse,
    RenderLogResponse,
)
from app.services import projects as project_service
from app.services import render as render_service

router = APIRouter(prefix="/projects/{project_id}/render-jobs", tags=["render"])
batch_router = APIRouter(prefix="/projects/{project_id}/render-batches", tags=["render"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _load_project(db: Session, organization: Organization, project_id: str) -> Project:
    try:
        return project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proyek tidak ditemukan.") from exc


def _job_response(job) -> RenderJobResponse:
    return RenderJobResponse(
        id=job.id,
        projectId=job.project_id,
        batchId=job.batch_id,
        mode=job.mode,
        status=job.status,
        progress=job.progress,
        attempts=job.attempts,
        maxAttempts=job.max_attempts,
        settings=job.settings or {},
        outputPath=job.output_path,
        error=job.error,
        createdAt=job.created_at,
        startedAt=job.started_at,
        completedAt=job.completed_at,
    )


@router.get("", response_model=RenderJobListResponse, summary="Daftar render job")
def list_jobs(project_id: str, db: DbSession, organization: CurrentOrganization) -> RenderJobListResponse:
    project = _load_project(db, organization, project_id)
    jobs = render_service.list_render_jobs(db, project)
    return RenderJobListResponse(items=[_job_response(job) for job in jobs], total=len(jobs))


@router.post("", response_model=RenderJobResponse, status_code=status.HTTP_201_CREATED, summary="Buat render job")
def create_job(
    project_id: str,
    payload: RenderJobCreate,
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> RenderJobResponse:
    project = _load_project(db, organization, project_id)
    from app.services import licenses

    try:
        licenses.enforce_limit(db, organization, "renders", settings)
    except licenses.LicenseLimitError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    try:
        job = render_service.create_render_job(db, organization, project, payload, settings)
    except render_service.RenderServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _job_response(job)


@router.get("/{job_id}", response_model=RenderJobResponse, summary="Detail render job")
def get_job(project_id: str, job_id: str, db: DbSession, organization: CurrentOrganization) -> RenderJobResponse:
    project = _load_project(db, organization, project_id)
    try:
        job = render_service.get_render_job(db, project, job_id)
    except render_service.RenderJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Render job tidak ditemukan.") from exc
    return _job_response(job)


@router.post("/{job_id}/cancel", response_model=RenderJobResponse, summary="Batalkan render job")
def cancel_job(project_id: str, job_id: str, db: DbSession, organization: CurrentOrganization) -> RenderJobResponse:
    project = _load_project(db, organization, project_id)
    try:
        job = render_service.cancel_render_job(db, project, job_id)
    except render_service.RenderJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Render job tidak ditemukan.") from exc
    return _job_response(job)


@router.post(
    "/{job_id}/dispatch",
    response_model=RenderJobResponse,
    summary="Kirim render job ke perangkat hybrid",
)
def dispatch_job(
    project_id: str,
    job_id: str,
    payload: RenderJobDispatchRequest,
    db: DbSession,
    organization: CurrentOrganization,
) -> RenderJobResponse:
    project = _load_project(db, organization, project_id)
    try:
        job = render_service.dispatch_render_job(
            db, organization, project, job_id, payload.deviceId
        )
    except render_service.RenderServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except render_service.RenderJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Render job tidak ditemukan.") from exc
    return _job_response(job)


@router.get("/{job_id}/logs", response_model=RenderLogListResponse, summary="Log render job")
def get_logs(project_id: str, job_id: str, db: DbSession, organization: CurrentOrganization) -> RenderLogListResponse:
    project = _load_project(db, organization, project_id)
    try:
        job = render_service.get_render_job(db, project, job_id)
    except render_service.RenderJobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Render job tidak ditemukan.") from exc
    from sqlalchemy import select

    from app.models.render import RenderLog

    logs = list(db.scalars(select(RenderLog).where(RenderLog.job_id == job.id).order_by(RenderLog.created_at)).all())
    return RenderLogListResponse(
        items=[RenderLogResponse(id=log.id, level=log.level, message=log.message, createdAt=log.created_at) for log in logs],
        total=len(logs),
    )


def _batch_response(db: Session, batch) -> RenderBatchResponse:
    jobs = render_service.get_batch_jobs(db, batch.id)
    return RenderBatchResponse(
        id=batch.id,
        projectId=batch.project_id,
        name=batch.name,
        status=batch.status,
        totalJobs=batch.total_jobs,
        startedAt=batch.started_at,
        completedAt=batch.completed_at,
        createdAt=batch.created_at,
        jobs=[_job_response(job) for job in jobs],
    )


@batch_router.get("", response_model=RenderBatchListResponse, summary="Daftar batch render")
def list_batches(
    project_id: str, db: DbSession, organization: CurrentOrganization
) -> RenderBatchListResponse:
    project = _load_project(db, organization, project_id)
    batches = render_service.list_render_batches(db, project)
    return RenderBatchListResponse(
        items=[_batch_response(db, batch) for batch in batches], total=len(batches)
    )


@batch_router.post(
    "",
    response_model=RenderBatchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Buat batch render untuk beberapa mode logika",
)
def create_batch(
    project_id: str,
    payload: RenderBatchCreate,
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> RenderBatchResponse:
    project = _load_project(db, organization, project_id)
    from app.services import licenses

    try:
        licenses.enforce_limit(
            db, organization, "renders", settings, count=len(dict.fromkeys(payload.modes))
        )
    except licenses.LicenseLimitError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    try:
        batch = render_service.create_render_batch(db, organization, project, payload, settings)
    except render_service.RenderServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _batch_response(db, batch)


@batch_router.get("/{batch_id}", response_model=RenderBatchResponse, summary="Detail batch render")
def get_batch(
    project_id: str, batch_id: str, db: DbSession, organization: CurrentOrganization
) -> RenderBatchResponse:
    project = _load_project(db, organization, project_id)
    try:
        batch = render_service.get_render_batch(db, project, batch_id)
    except render_service.RenderBatchNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Batch render tidak ditemukan."
        ) from exc
    return _batch_response(db, batch)
