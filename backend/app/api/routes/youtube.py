"""YouTube Agent endpoints (PHASE 7)."""

from __future__ import annotations

from html import escape
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.identity import Organization
from app.models.projects import Project
from app.schemas.youtube import (
    AnalyticsListResponse,
    AnalyticsSyncRequest,
    AnalyticsSyncResponse,
    OAuthStartResponse,
    UploadCreate,
    UploadListResponse,
    UploadResponse,
    UploadUpdate,
    YouTubeChannelListResponse,
    YouTubeChannelResponse,
    YouTubeStatusResponse,
)
from app.services import projects as project_service
from app.services import youtube as youtube_service

router = APIRouter(prefix="/youtube", tags=["youtube"])
project_router = APIRouter(prefix="/projects/{project_id}/youtube", tags=["youtube"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentOrganization = Annotated[Organization, Depends(get_current_organization)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _load_project(db: Session, organization: Organization, project_id: str) -> Project:
    try:
        return project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Proyek tidak ditemukan."
        ) from exc


def _channel_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="Channel YouTube tidak ditemukan."
    )


def _upload_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="Upload YouTube tidak ditemukan."
    )


def _service_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/status", response_model=YouTubeStatusResponse, summary="Status YouTube Agent")
def youtube_status(
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> YouTubeStatusResponse:
    channels = youtube_service.list_channels(db, organization)
    return YouTubeStatusResponse(
        oauthConfigured=settings.youtube_oauth_configured,
        redirectUri=settings.google_oauth_redirect_uri,
        channelsCount=len(channels),
    )


@router.post("/oauth/start", response_model=OAuthStartResponse, summary="Mulai hubungkan channel")
def oauth_start(
    organization: CurrentOrganization,
    settings: AppSettings,
) -> OAuthStartResponse:
    try:
        url = youtube_service.start_oauth_url(organization, settings)
    except youtube_service.YouTubeServiceError as exc:
        raise _service_error(exc) from exc
    return OAuthStartResponse(authorizeUrl=url)


@router.get(
    "/oauth/callback",
    response_class=HTMLResponse,
    summary="Callback Google OAuth",
)
def oauth_callback(
    db: DbSession,
    settings: AppSettings,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> HTMLResponse:
    if error:
        return HTMLResponse(
            content=_callback_html("Akses Google dibatalkan.", f"Google mengembalikan: {error}", False),
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if not code or not state:
        return HTMLResponse(
            content=_callback_html("Parameter OAuth tidak lengkap.", "Kode atau state tidak ada.", False),
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    try:
        channel = youtube_service.complete_oauth_callback(
            db, settings, code=code, state=state
        )
    except youtube_service.YouTubeServiceError as exc:
        return HTMLResponse(
            content=_callback_html("Channel gagal dihubungkan.", str(exc), False),
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return HTMLResponse(
        content=_callback_html(
            "Channel YouTube terhubung.",
            f"{channel.title} ({channel.google_channel_id}) sudah tersimpan. Tutup tab ini lalu muat ulang halaman YouTube Agent.",
            True,
        )
    )


def _callback_html(title: str, message: str, ok: bool) -> str:
    color = "#34d399" if ok else "#fb7185"
    return f"""<!doctype html>
<html lang="id">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)}</title></head>
<body style="margin:0;padding:32px;background:#070d1a;color:#e2e8f0;font-family:system-ui,sans-serif">
  <main style="max-width:560px;margin:10vh auto;padding:28px;border:1px solid #1e293b;border-radius:20px;background:#0d1528">
    <h1 style="margin:0 0 12px;font-size:22px;color:{color}">{escape(title)}</h1>
    <p style="margin:0;line-height:1.6;color:#cbd5e1">{escape(message)}</p>
  </main>
</body>
</html>"""


@router.get("/channels", response_model=YouTubeChannelListResponse, summary="Daftar channel")
def list_channels(
    db: DbSession, organization: CurrentOrganization
) -> YouTubeChannelListResponse:
    items = youtube_service.list_channels(db, organization)
    return YouTubeChannelListResponse(items=items, total=len(items))


@router.post(
    "/channels/{channel_id}/sync",
    response_model=YouTubeChannelResponse,
    summary="Sinkronkan info channel",
)
def sync_channel(
    channel_id: str,
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> YouTubeChannelResponse:
    try:
        channel = youtube_service.get_channel(db, organization, channel_id)
        return youtube_service.sync_channel(db, organization, channel, settings)
    except youtube_service.YouTubeChannelNotFoundError as exc:
        raise _channel_not_found() from exc
    except youtube_service.YouTubeServiceError as exc:
        raise _service_error(exc) from exc


@router.delete(
    "/channels/{channel_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Putuskan channel",
)
def delete_channel(
    channel_id: str,
    db: DbSession,
    organization: CurrentOrganization,
) -> None:
    try:
        channel = youtube_service.get_channel(db, organization, channel_id)
        youtube_service.delete_channel(db, organization, channel)
    except youtube_service.YouTubeChannelNotFoundError as exc:
        raise _channel_not_found() from exc


@router.get(
    "/channels/{channel_id}/analytics",
    response_model=AnalyticsListResponse,
    summary="Analitik channel",
)
def list_analytics(
    channel_id: str,
    db: DbSession,
    organization: CurrentOrganization,
    limit: int = Query(default=14, ge=1, le=100),
) -> AnalyticsListResponse:
    try:
        channel = youtube_service.get_channel(db, organization, channel_id)
    except youtube_service.YouTubeChannelNotFoundError as exc:
        raise _channel_not_found() from exc
    items = youtube_service.list_analytics(db, channel, limit=limit)
    return AnalyticsListResponse(items=items, total=len(items))


@router.post(
    "/channels/{channel_id}/analytics/sync",
    response_model=AnalyticsSyncResponse,
    summary="Sinkronkan analitik channel",
)
def sync_analytics(
    channel_id: str,
    payload: AnalyticsSyncRequest,
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> AnalyticsSyncResponse:
    try:
        channel = youtube_service.get_channel(db, organization, channel_id)
        synced, items = youtube_service.sync_analytics(
            db, organization, channel, settings, days=payload.days
        )
    except youtube_service.YouTubeChannelNotFoundError as exc:
        raise _channel_not_found() from exc
    except youtube_service.YouTubeServiceError as exc:
        raise _service_error(exc) from exc
    return AnalyticsSyncResponse(synced=synced, items=items, total=len(items))


@project_router.get(
    "/uploads", response_model=UploadListResponse, summary="Daftar upload proyek"
)
def list_uploads(
    project_id: str,
    db: DbSession,
    organization: CurrentOrganization,
) -> UploadListResponse:
    project = _load_project(db, organization, project_id)
    items = youtube_service.list_uploads(db, project)
    return UploadListResponse(items=items, total=len(items))


@project_router.post(
    "/uploads",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Buat draft upload",
)
def create_upload(
    project_id: str,
    payload: UploadCreate,
    db: DbSession,
    organization: CurrentOrganization,
) -> UploadResponse:
    project = _load_project(db, organization, project_id)
    try:
        return youtube_service.create_upload(db, organization, project, payload)
    except youtube_service.YouTubeServiceError as exc:
        raise _service_error(exc) from exc


@project_router.patch(
    "/uploads/{upload_id}", response_model=UploadResponse, summary="Ubah draft upload"
)
def update_upload(
    project_id: str,
    upload_id: str,
    payload: UploadUpdate,
    db: DbSession,
    organization: CurrentOrganization,
) -> UploadResponse:
    project = _load_project(db, organization, project_id)
    try:
        upload = youtube_service.get_upload(db, project, upload_id)
        return youtube_service.update_upload(db, organization, project, upload, payload)
    except youtube_service.YouTubeUploadNotFoundError as exc:
        raise _upload_not_found() from exc
    except youtube_service.YouTubeServiceError as exc:
        raise _service_error(exc) from exc


@project_router.delete(
    "/uploads/{upload_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Hapus draft upload",
)
def delete_upload(
    project_id: str,
    upload_id: str,
    db: DbSession,
    organization: CurrentOrganization,
) -> None:
    project = _load_project(db, organization, project_id)
    try:
        upload = youtube_service.get_upload(db, project, upload_id)
        youtube_service.delete_upload(db, organization, upload)
    except youtube_service.YouTubeUploadNotFoundError as exc:
        raise _upload_not_found() from exc
    except youtube_service.YouTubeServiceError as exc:
        raise _service_error(exc) from exc


@project_router.post(
    "/uploads/{upload_id}/publish",
    response_model=UploadResponse,
    summary="Upload atau jadwalkan video",
)
def publish_upload(
    project_id: str,
    upload_id: str,
    db: DbSession,
    organization: CurrentOrganization,
    settings: AppSettings,
) -> UploadResponse:
    project = _load_project(db, organization, project_id)
    try:
        upload = youtube_service.get_upload(db, project, upload_id)
        return youtube_service.publish_upload(db, organization, project, upload, settings)
    except youtube_service.YouTubeUploadNotFoundError as exc:
        raise _upload_not_found() from exc
    except youtube_service.YouTubeServiceError as exc:
        raise _service_error(exc) from exc


@project_router.post(
    "/uploads/{upload_id}/cancel",
    response_model=UploadResponse,
    summary="Batalkan antrean atau jadwal upload",
)
def cancel_upload(
    project_id: str,
    upload_id: str,
    db: DbSession,
    organization: CurrentOrganization,
) -> UploadResponse:
    project = _load_project(db, organization, project_id)
    try:
        upload = youtube_service.get_upload(db, project, upload_id)
        return youtube_service.cancel_upload(db, organization, upload)
    except youtube_service.YouTubeUploadNotFoundError as exc:
        raise _upload_not_found() from exc
    except youtube_service.YouTubeServiceError as exc:
        raise _service_error(exc) from exc
