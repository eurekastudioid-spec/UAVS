"""YouTube Agent service: OAuth channels, upload drafts, schedule, and analytics (PHASE 7)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from engine.youtube import OAuthStateError, make_oauth_state, parse_oauth_state
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import SessionLocal
from app.models.identity import AuditLog, Organization
from app.models.projects import Project
from app.models.render import RenderJob
from app.models.youtube import (
    YouTubeAnalytics,
    YouTubeChannel,
    YouTubeToken,
    YouTubeUpload,
)
from app.schemas.projects import as_utc
from app.schemas.youtube import (
    AnalyticsResponse,
    UploadCreate,
    UploadResponse,
    UploadUpdate,
    YouTubeChannelResponse,
)
from app.services import youtube_client, youtube_queue
from app.services.youtube_crypto import (
    YouTubeCryptoError,
    decrypt_token,
    encrypt_token,
    state_secret,
)

UPLOAD_UPLOADED = "uploaded"
UPLOAD_EDITABLE = {"draft", "failed"}
SCHEDULE_REQUIRED_NOTE = (
    "Upload terjadwal harus memakai privasi private agar publishAt diterima YouTube."
)


class YouTubeServiceError(Exception):
    """Invalid YouTube configuration or operation."""


class YouTubeChannelNotFoundError(YouTubeServiceError):
    """The YouTube channel does not exist or belongs to another organization."""


class YouTubeUploadNotFoundError(YouTubeServiceError):
    """The YouTube upload does not exist or belongs to another project."""


def _audit(
    db: Session,
    organization_id: str | None,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            organization_id=organization_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
        )
    )


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def get_channel(db: Session, organization: Organization, channel_id: str) -> YouTubeChannel:
    channel = db.get(YouTubeChannel, channel_id)
    if channel is None or channel.organization_id != organization.id:
        raise YouTubeChannelNotFoundError(channel_id)
    return channel


def _channel_response(db: Session, channel: YouTubeChannel) -> YouTubeChannelResponse:
    upload_count = db.scalar(
        select(func.count(YouTubeUpload.id)).where(YouTubeUpload.channel_id == channel.id)
    )
    return YouTubeChannelResponse(
        id=channel.id,
        googleChannelId=channel.google_channel_id,
        title=channel.title,
        handle=channel.handle,
        thumbnailUrl=channel.thumbnail_url,
        connectedAt=as_utc(channel.connected_at) if channel.connected_at else None,
        lastSyncedAt=as_utc(channel.last_synced_at) if channel.last_synced_at else None,
        uploadCount=int(upload_count or 0),
    )


def list_channels(db: Session, organization: Organization) -> list[YouTubeChannelResponse]:
    rows = list(
        db.scalars(
            select(YouTubeChannel)
            .where(YouTubeChannel.organization_id == organization.id)
            .order_by(YouTubeChannel.connected_at.desc(), YouTubeChannel.created_at.desc())
        ).all()
    )
    return [_channel_response(db, row) for row in rows]


def delete_channel(db: Session, organization: Organization, channel: YouTubeChannel) -> None:
    channel_id = channel.id
    title = channel.title
    db.delete(channel)
    _audit(
        db,
        organization.id,
        "youtube.channel.disconnected",
        "youtube_channel",
        channel_id,
        {"title": title},
    )
    db.commit()


def start_oauth_url(organization: Organization, settings: Settings) -> str:
    if not settings.youtube_oauth_configured:
        raise YouTubeServiceError(
            "Google OAuth belum dikonfigurasi. Isi GOOGLE_OAUTH_CLIENT_ID dan "
            "GOOGLE_OAUTH_CLIENT_SECRET di .env backend."
        )
    try:
        state = make_oauth_state(organization.id, state_secret(settings))
    except YouTubeCryptoError as exc:
        raise YouTubeServiceError(str(exc)) from exc
    params = {
        "client_id": settings.google_oauth_client_id,
        "redirect_uri": settings.google_oauth_redirect_uri,
        "response_type": "code",
        "scope": " ".join(youtube_client.YOUTUBE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{youtube_client.GOOGLE_AUTHORIZE_URL}?{urlencode(params)}"


def complete_oauth_callback(
    db: Session,
    settings: Settings,
    *,
    code: str,
    state: str,
) -> YouTubeChannel:
    if not settings.youtube_oauth_configured:
        raise YouTubeServiceError(
            "Google OAuth belum dikonfigurasi di backend."
        )
    try:
        organization_id = parse_oauth_state(state, state_secret(settings))
    except (OAuthStateError, YouTubeCryptoError) as exc:
        raise YouTubeServiceError(str(exc)) from exc
    organization = db.get(Organization, organization_id)
    if organization is None:
        raise YouTubeServiceError("Organisasi pada state OAuth tidak ditemukan.")
    try:
        token_payload = youtube_client.exchange_code(code, settings)
        access_token = str(token_payload["access_token"])
        info = youtube_client.fetch_channel(access_token)
    except youtube_client.YouTubeAPIError as exc:
        raise YouTubeServiceError(str(exc)) from exc
    google_channel_id = info.get("id")
    if not google_channel_id:
        raise YouTubeServiceError("Channel YouTube tidak memiliki ID.")
    channel = db.scalar(
        select(YouTubeChannel).where(YouTubeChannel.google_channel_id == google_channel_id)
    )
    now = datetime.now(UTC)
    if channel is not None and channel.organization_id != organization.id:
        raise YouTubeServiceError("Channel YouTube ini sudah terhubung ke organisasi lain.")
    existing_token = (
        db.scalar(select(YouTubeToken).where(YouTubeToken.channel_id == channel.id))
        if channel is not None
        else None
    )
    refresh_token = token_payload.get("refresh_token")
    if not refresh_token:
        if existing_token is None:
            raise YouTubeServiceError(
                "Google tidak mengirim refresh token. Cabut akses aplikasi lalu hubungkan ulang."
            )
        try:
            refresh_token = decrypt_token(existing_token.refresh_token_encrypted, settings)
        except YouTubeCryptoError as exc:
            raise YouTubeServiceError(str(exc)) from exc
    try:
        access_encrypted = encrypt_token(access_token, settings)
        refresh_encrypted = encrypt_token(str(refresh_token), settings)
    except YouTubeCryptoError as exc:
        raise YouTubeServiceError(str(exc)) from exc
    if channel is None:
        channel = YouTubeChannel(
            organization_id=organization.id,
            google_channel_id=google_channel_id,
            title=info.get("title") or "Channel YouTube",
            connected_at=now,
        )
        db.add(channel)
        db.flush()
    channel.title = info.get("title") or channel.title
    channel.handle = info.get("handle")
    channel.thumbnail_url = info.get("thumbnailUrl")
    channel.last_synced_at = now
    expires_at = now + timedelta(seconds=int(token_payload.get("expires_in", 3600)))
    scopes = str(token_payload.get("scope") or " ".join(youtube_client.YOUTUBE_SCOPES))
    if existing_token is None:
        db.add(
            YouTubeToken(
                channel_id=channel.id,
                access_token_encrypted=access_encrypted,
                refresh_token_encrypted=refresh_encrypted,
                token_expires_at=expires_at,
                scopes=scopes,
            )
        )
    else:
        existing_token.access_token_encrypted = access_encrypted
        existing_token.refresh_token_encrypted = refresh_encrypted
        existing_token.token_expires_at = expires_at
        existing_token.scopes = scopes
    _audit(
        db,
        organization.id,
        "youtube.channel.connected",
        "youtube_channel",
        channel.id,
        {"googleChannelId": channel.google_channel_id, "title": channel.title},
    )
    db.commit()
    db.refresh(channel)
    return channel


def _ensure_access_token(
    db: Session, channel: YouTubeChannel, settings: Settings
) -> str:
    token = db.scalar(select(YouTubeToken).where(YouTubeToken.channel_id == channel.id))
    if token is None:
        raise YouTubeServiceError("Token channel tidak ditemukan; hubungkan ulang channel.")
    now = datetime.now(UTC)
    expires_at = as_utc(token.token_expires_at) if token.token_expires_at else None
    try:
        access_token = decrypt_token(token.access_token_encrypted, settings)
    except YouTubeCryptoError as exc:
        raise YouTubeServiceError(str(exc)) from exc
    if expires_at is not None and expires_at <= now + timedelta(seconds=60):
        try:
            refresh_token = decrypt_token(token.refresh_token_encrypted, settings)
            payload = youtube_client.refresh_access_token(refresh_token, settings)
            access_token = str(payload["access_token"])
            token.access_token_encrypted = encrypt_token(access_token, settings)
            if payload.get("refresh_token"):
                token.refresh_token_encrypted = encrypt_token(
                    str(payload["refresh_token"]), settings
                )
            token.token_expires_at = now + timedelta(
                seconds=int(payload.get("expires_in", 3600))
            )
            db.commit()
        except (YouTubeCryptoError, youtube_client.YouTubeAPIError) as exc:
            raise YouTubeServiceError(f"Token YouTube tidak dapat diperbarui: {exc}") from exc
    return access_token


def sync_channel(
    db: Session, organization: Organization, channel: YouTubeChannel, settings: Settings
) -> YouTubeChannelResponse:
    access_token = _ensure_access_token(db, channel, settings)
    try:
        info = youtube_client.fetch_channel(access_token)
    except youtube_client.YouTubeAPIError as exc:
        raise YouTubeServiceError(str(exc)) from exc
    channel.title = info.get("title") or channel.title
    channel.handle = info.get("handle")
    channel.thumbnail_url = info.get("thumbnailUrl")
    channel.last_synced_at = datetime.now(UTC)
    _audit(
        db,
        organization.id,
        "youtube.channel.synced",
        "youtube_channel",
        channel.id,
        {"title": channel.title},
    )
    db.commit()
    db.refresh(channel)
    return _channel_response(db, channel)


def _analytics_response(row: YouTubeAnalytics) -> AnalyticsResponse:
    return AnalyticsResponse(
        id=row.id,
        channelId=row.channel_id,
        date=row.date,
        videoId=row.video_id,
        views=row.views,
        watchTimeMinutes=row.watch_time_minutes,
        subscribersGained=row.subscribers_gained,
        subscribersLost=row.subscribers_lost,
        estimatedRevenueMicros=row.estimated_revenue_micros,
        rpmMicros=row.rpm_micros,
        impressions=row.impressions,
        ctrPercent=row.ctr_percent,
        fetchedAt=as_utc(row.fetched_at),
    )


def list_analytics(
    db: Session, channel: YouTubeChannel, *, limit: int = 14
) -> list[AnalyticsResponse]:
    rows = list(
        db.scalars(
            select(YouTubeAnalytics)
            .where(YouTubeAnalytics.channel_id == channel.id)
            .order_by(YouTubeAnalytics.date.desc())
            .limit(limit)
        ).all()
    )
    return [_analytics_response(row) for row in rows]


def sync_analytics(
    db: Session,
    organization: Organization,
    channel: YouTubeChannel,
    settings: Settings,
    *,
    days: int = 7,
) -> tuple[int, list[AnalyticsResponse]]:
    end_date = datetime.now(UTC).date()
    start_date = end_date - timedelta(days=max(0, days - 1))
    access_token = _ensure_access_token(db, channel, settings)
    try:
        rows = youtube_client.fetch_analytics(
            access_token, start_date=start_date, end_date=end_date
        )
    except youtube_client.YouTubeAPIError as exc:
        raise YouTubeServiceError(str(exc)) from exc
    now = datetime.now(UTC)
    synced = 0
    for item in rows:
        row_date: date = item["date"]
        row = db.scalar(
            select(YouTubeAnalytics).where(
                YouTubeAnalytics.channel_id == channel.id,
                YouTubeAnalytics.date == row_date,
                YouTubeAnalytics.video_id.is_(None),
            )
        )
        if row is None:
            row = YouTubeAnalytics(channel_id=channel.id, date=row_date, video_id=None)
            db.add(row)
        row.views = item.get("views")
        row.watch_time_minutes = item.get("watchTimeMinutes")
        row.subscribers_gained = item.get("subscribersGained")
        row.subscribers_lost = item.get("subscribersLost")
        row.raw = item.get("raw")
        row.fetched_at = now
        synced += 1
    channel.last_synced_at = now
    _audit(
        db,
        organization.id,
        "youtube.analytics.synced",
        "youtube_channel",
        channel.id,
        {"days": days, "rows": synced},
    )
    db.commit()
    return synced, list_analytics(db, channel, limit=max(days, 30))


def _normalize_tags(tags: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in tags:
        tag = raw.strip()
        if not tag or tag in seen:
            continue
        seen.add(tag)
        result.append(tag)
    if sum(len(tag) for tag in result) + max(0, len(result) - 1) > 500:
        raise YouTubeServiceError("Total panjang tag melebihi 500 karakter.")
    return result


def _normalize_scheduled(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return _utc(value)


def _validate_schedule(privacy: str, scheduled_at: datetime | None) -> None:
    if scheduled_at is not None and privacy != "private":
        raise YouTubeServiceError(SCHEDULE_REQUIRED_NOTE)


def _load_render_job(db: Session, project: Project, render_job_id: str) -> RenderJob:
    job = db.get(RenderJob, render_job_id)
    if job is None or job.project_id != project.id:
        raise YouTubeServiceError("Render job tidak ditemukan pada proyek ini.")
    if job.status != "completed":
        raise YouTubeServiceError("Render job belum selesai; upload membutuhkan hasil render.")
    if not job.output_path:
        raise YouTubeServiceError("Render job belum memiliki file output.")
    if not Path(job.output_path).is_file():
        raise YouTubeServiceError("File hasil render tidak ditemukan di disk.")
    return job


def _upload_response(db: Session, upload: YouTubeUpload) -> UploadResponse:
    channel = db.get(YouTubeChannel, upload.channel_id)
    return UploadResponse(
        id=upload.id,
        projectId=upload.project_id,
        channelId=upload.channel_id,
        channelTitle=channel.title if channel is not None else "Channel tidak ditemukan",
        renderJobId=upload.render_job_id,
        youtubeVideoId=upload.youtube_video_id,
        title=upload.title,
        description=upload.description,
        tags=list(upload.tags or []),
        categoryId=upload.category_id,
        privacyStatus=upload.privacy_status,
        scheduledAt=as_utc(upload.scheduled_at) if upload.scheduled_at else None,
        status=upload.status,
        error=upload.error,
        uploadedAt=as_utc(upload.uploaded_at) if upload.uploaded_at else None,
        createdAt=as_utc(upload.created_at),
        updatedAt=as_utc(upload.updated_at),
    )


def list_uploads(db: Session, project: Project) -> list[UploadResponse]:
    rows = list(
        db.scalars(
            select(YouTubeUpload)
            .where(YouTubeUpload.project_id == project.id)
            .order_by(YouTubeUpload.created_at.desc())
        ).all()
    )
    return [_upload_response(db, row) for row in rows]


def get_upload(db: Session, project: Project, upload_id: str) -> YouTubeUpload:
    upload = db.get(YouTubeUpload, upload_id)
    if upload is None or upload.project_id != project.id:
        raise YouTubeUploadNotFoundError(upload_id)
    return upload


def create_upload(
    db: Session,
    organization: Organization,
    project: Project,
    payload: UploadCreate,
) -> UploadResponse:
    channel = get_channel(db, organization, payload.channelId)
    _load_render_job(db, project, payload.renderJobId)
    tags = _normalize_tags(payload.tags)
    scheduled_at = _normalize_scheduled(payload.scheduledAt)
    _validate_schedule(payload.privacyStatus, scheduled_at)
    upload = YouTubeUpload(
        channel_id=channel.id,
        project_id=project.id,
        render_job_id=payload.renderJobId,
        title=payload.title,
        description=payload.description,
        tags=tags,
        category_id=payload.categoryId,
        privacy_status=payload.privacyStatus,
        scheduled_at=scheduled_at,
        status="draft",
    )
    db.add(upload)
    db.flush()
    _audit(
        db,
        organization.id,
        "youtube.upload.created",
        "youtube_upload",
        upload.id,
        {"projectId": project.id, "channelId": channel.id, "title": upload.title},
    )
    db.commit()
    db.refresh(upload)
    return _upload_response(db, upload)


def update_upload(
    db: Session,
    organization: Organization,
    project: Project,
    upload: YouTubeUpload,
    payload: UploadUpdate,
) -> UploadResponse:
    if upload.status not in UPLOAD_EDITABLE:
        raise YouTubeServiceError("Hanya draft atau upload gagal yang dapat diubah.")
    fields = payload.model_fields_set
    if payload.channelId is not None and payload.channelId != upload.channel_id:
        upload.channel_id = get_channel(db, organization, payload.channelId).id
    if payload.renderJobId is not None and payload.renderJobId != upload.render_job_id:
        _load_render_job(db, project, payload.renderJobId)
        upload.render_job_id = payload.renderJobId
    if "title" in fields and payload.title is not None:
        upload.title = payload.title
    if "description" in fields and payload.description is not None:
        upload.description = payload.description
    if "tags" in fields and payload.tags is not None:
        upload.tags = _normalize_tags(payload.tags)
    if "categoryId" in fields and payload.categoryId is not None:
        upload.category_id = payload.categoryId
    if "privacyStatus" in fields and payload.privacyStatus is not None:
        upload.privacy_status = payload.privacyStatus
    if "scheduledAt" in fields:
        upload.scheduled_at = _normalize_scheduled(payload.scheduledAt)
    _validate_schedule(
        upload.privacy_status,
        as_utc(upload.scheduled_at) if upload.scheduled_at else None,
    )
    if upload.status == "failed":
        upload.status = "draft"
        upload.error = None
    _audit(
        db,
        organization.id,
        "youtube.upload.updated",
        "youtube_upload",
        upload.id,
        {"title": upload.title, "privacyStatus": upload.privacy_status},
    )
    db.commit()
    db.refresh(upload)
    return _upload_response(db, upload)


def delete_upload(
    db: Session, organization: Organization, upload: YouTubeUpload
) -> None:
    if upload.status in {"uploading", UPLOAD_UPLOADED}:
        raise YouTubeServiceError(
            "Upload yang sedang berjalan atau sudah selesai tidak dapat dihapus."
        )
    upload_id = upload.id
    db.delete(upload)
    _audit(
        db,
        organization.id,
        "youtube.upload.deleted",
        "youtube_upload",
        upload_id,
        {},
    )
    db.commit()


def publish_upload(
    db: Session,
    organization: Organization,
    project: Project,
    upload: YouTubeUpload,
    settings: Settings,
) -> UploadResponse:
    if upload.status in {"uploading", UPLOAD_UPLOADED, "queued"}:
        raise YouTubeServiceError("Upload sudah dalam antrean, berjalan, atau selesai.")
    if upload.status not in {"draft", "failed", "scheduled"}:
        raise YouTubeServiceError("Upload tidak dapat dipublikasikan dari status ini.")
    channel = get_channel(db, organization, upload.channel_id)
    token = db.scalar(select(YouTubeToken).where(YouTubeToken.channel_id == channel.id))
    if token is None:
        raise YouTubeServiceError("Channel belum terhubung dengan token; hubungkan ulang.")
    if upload.render_job_id:
        _load_render_job(db, project, upload.render_job_id)
    if not settings.youtube_oauth_configured:
        raise YouTubeServiceError("Google OAuth belum dikonfigurasi di backend.")
    scheduled_at = as_utc(upload.scheduled_at) if upload.scheduled_at else None
    if scheduled_at is not None and scheduled_at > datetime.now(UTC):
        upload.status = "scheduled"
    else:
        upload.status = "queued"
        upload.scheduled_at = None
    upload.error = None
    _audit(
        db,
        organization.id,
        "youtube.upload.published",
        "youtube_upload",
        upload.id,
        {"status": upload.status, "scheduledAt": upload.scheduled_at.isoformat() if upload.scheduled_at else None},
    )
    db.commit()
    db.refresh(upload)
    if upload.status == "queued":
        youtube_queue.notify()
    return _upload_response(db, upload)


def cancel_upload(
    db: Session, organization: Organization, upload: YouTubeUpload
) -> UploadResponse:
    if upload.status not in {"scheduled", "queued", "failed"}:
        raise YouTubeServiceError(
            "Hanya upload terjadwal, antre, atau gagal yang dapat dibatalkan."
        )
    upload.status = "draft"
    upload.error = None
    _audit(
        db,
        organization.id,
        "youtube.upload.cancelled",
        "youtube_upload",
        upload.id,
        {},
    )
    db.commit()
    db.refresh(upload)
    return _upload_response(db, upload)


def recover_stuck_uploads(
    db: Session, *, older_than_seconds: float = 0
) -> int:
    """Mark uploads left in ``uploading`` after a crash or stuck worker as failed.

    A failed upload can be edited and published again. We do not mark it queued,
    because a previous process may already have sent part of the video to YouTube.
    """
    cutoff = datetime.now(UTC) - timedelta(seconds=max(0.0, float(older_than_seconds)))
    rows = list(
        db.scalars(select(YouTubeUpload).where(YouTubeUpload.status == "uploading")).all()
    )
    recovered = 0
    for upload in rows:
        if older_than_seconds and as_utc(upload.updated_at) > cutoff:
            continue
        upload.status = "failed"
        upload.error = (
            "Upload terputus saat proses berjalan. Periksa YouTube, lalu publikasikan ulang."
        )
        channel = db.get(YouTubeChannel, upload.channel_id)
        organization_id = channel.organization_id if channel is not None else None
        _audit(
            db,
            organization_id,
            "youtube.upload.recovered",
            "youtube_upload",
            upload.id,
            {"error": upload.error},
        )
        recovered += 1
    if recovered:
        db.commit()
    return recovered




def next_upload_id(session_factory=SessionLocal) -> str | None:
    now = datetime.now(UTC)
    with session_factory() as db:
        rows = list(
            db.scalars(
                select(YouTubeUpload)
                .where(YouTubeUpload.status.in_(["queued", "scheduled"]))
                .order_by(YouTubeUpload.created_at)
            ).all()
        )
        for row in rows:
            if row.status == "queued":
                return row.id
            if row.scheduled_at is not None and as_utc(row.scheduled_at) <= now:
                return row.id
    return None


def process_upload(
    upload_id: str, settings: Settings, session_factory=SessionLocal
) -> None:
    with session_factory() as db:
        upload = db.get(YouTubeUpload, upload_id)
        if upload is None or upload.status not in {"queued", "scheduled"}:
            return
        if (
            upload.status == "scheduled"
            and upload.scheduled_at is not None
            and as_utc(upload.scheduled_at) > datetime.now(UTC)
        ):
            return
        channel = db.get(YouTubeChannel, upload.channel_id)
        organization_id = channel.organization_id if channel is not None else None
        render_job = db.get(RenderJob, upload.render_job_id) if upload.render_job_id else None
        upload.status = "uploading"
        upload.error = None
        db.commit()
        try:
            if channel is None:
                raise YouTubeServiceError("Channel YouTube sudah tidak tersedia.")
            token = db.scalar(
                select(YouTubeToken).where(YouTubeToken.channel_id == channel.id)
            )
            if token is None:
                raise YouTubeServiceError("Token channel tidak ditemukan.")
            access_token = _ensure_access_token(db, channel, settings)
            if render_job is None or not render_job.output_path:
                raise YouTubeServiceError("Render job tidak memiliki file output.")
            path = Path(render_job.output_path)
            if not path.is_file():
                raise YouTubeServiceError("File hasil render tidak ditemukan di disk.")
            scheduled_for_future = (
                upload.scheduled_at is not None
                and as_utc(upload.scheduled_at) > datetime.now(UTC)
            )
            metadata: dict[str, Any] = {
                "snippet": {
                    "title": upload.title,
                    "description": upload.description,
                    "tags": list(upload.tags or []),
                    "categoryId": upload.category_id or "22",
                },
                "status": {
                    "privacyStatus": "private" if scheduled_for_future else upload.privacy_status,
                },
            }
            if scheduled_for_future:
                publish_at = as_utc(upload.scheduled_at).isoformat().replace("+00:00", "Z")
                metadata["status"]["publishAt"] = publish_at
            video_id = youtube_client.upload_video(
                access_token,
                path,
                metadata,
                progress_callback=lambda sent, total: None,
                timeout=float(settings.youtube_upload_timeout_seconds),
            )
            upload.status = UPLOAD_UPLOADED
            upload.youtube_video_id = video_id
            upload.uploaded_at = datetime.now(UTC)
            upload.error = None
            _audit(
                db,
                organization_id,
                "youtube.upload.uploaded",
                "youtube_upload",
                upload.id,
                {"videoId": video_id, "title": upload.title},
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            failed = db.get(YouTubeUpload, upload_id)
            if failed is None:
                return
            failed.status = "failed"
            failed.error = str(exc)
            _audit(
                db,
                organization_id,
                "youtube.upload.failed",
                "youtube_upload",
                failed.id,
                {"error": failed.error},
            )
            db.commit()
