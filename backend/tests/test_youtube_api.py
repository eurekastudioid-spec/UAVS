"""YouTube Agent API and client tests (PHASE 7)."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from engine.youtube import OAuthStateError, make_oauth_state, parse_oauth_state
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.models.identity import Organization
from app.models.projects import Project
from app.models.render import RenderJob
from app.models.youtube import YouTubeChannel, YouTubeToken, YouTubeUpload
from app.services import youtube as youtube_service
from app.services import youtube_client, youtube_queue
from app.services.youtube_crypto import (
    decrypt_token,
    encrypt_token,
    state_secret,
)


def test_oauth_state_sign_and_verify() -> None:
    state = make_oauth_state("org-1", "rahasia", now=1000, ttl_seconds=60)
    assert parse_oauth_state(state, "rahasia", now=1010) == "org-1"
    with pytest.raises(OAuthStateError):
        parse_oauth_state(state, "salah", now=1010)
    with pytest.raises(OAuthStateError):
        parse_oauth_state(state, "rahasia", now=2000)
    with pytest.raises(OAuthStateError):
        parse_oauth_state("bukan-state", "rahasia", now=1010)


def test_token_encryption_roundtrip(test_settings: Settings) -> None:
    encrypted = encrypt_token("access-rahasia", test_settings)
    assert encrypted != "access-rahasia"
    assert decrypt_token(encrypted, test_settings) == "access-rahasia"


def _start_state(client, test_settings: Settings) -> str:
    response = client.post("/api/v1/youtube/oauth/start")
    assert response.status_code == 200, response.text
    url = response.json()["authorizeUrl"]
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "client_id=test-client-id" in url
    assert "youtube.upload" in url
    state = httpx.URL(url).params["state"]
    assert parse_oauth_state(state, state_secret(test_settings))
    return state


def _connect_channel(client, monkeypatch, test_settings: Settings) -> str:
    state = _start_state(client, test_settings)
    monkeypatch.setattr(
        youtube_client,
        "exchange_code",
        lambda code, settings: {
            "access_token": "access-1",
            "refresh_token": "refresh-1",
            "expires_in": 3600,
            "scope": "youtube.upload",
        },
    )
    monkeypatch.setattr(
        youtube_client,
        "fetch_channel",
        lambda token: {
            "id": "UC-test-channel",
            "title": "Channel Uji",
            "handle": "@channeluji",
            "thumbnailUrl": "https://example.invalid/thumb.png",
        },
    )
    callback = client.get(
        "/api/v1/youtube/oauth/callback",
        params={"code": "kode-google", "state": state},
    )
    assert callback.status_code == 200, callback.text
    assert "Channel Uji" in callback.text
    channels = client.get("/api/v1/youtube/channels").json()["items"]
    assert len(channels) == 1
    return channels[0]["id"]


def test_oauth_callback_rejects_bad_state(client) -> None:
    response = client.get(
        "/api/v1/youtube/oauth/callback", params={"code": "x", "state": "palsu"}
    )
    assert response.status_code == 400
    assert "tidak valid" in response.text or "State" in response.text


def test_channel_connect_encrypts_token_and_disconnect(
    client, db_session, monkeypatch, test_settings
) -> None:
    status = client.get("/api/v1/youtube/status")
    assert status.status_code == 200
    assert status.json()["oauthConfigured"] is True
    assert status.json()["channelsCount"] == 0

    channel_id = _connect_channel(client, monkeypatch, test_settings)
    channel = db_session.get(YouTubeChannel, channel_id)
    assert channel is not None
    assert channel.title == "Channel Uji"
    assert channel.handle == "@channeluji"
    token = db_session.scalar(select(YouTubeToken).where(YouTubeToken.channel_id == channel_id))
    assert token is not None
    assert token.access_token_encrypted != "access-1"
    assert decrypt_token(token.access_token_encrypted, test_settings) == "access-1"
    assert decrypt_token(token.refresh_token_encrypted, test_settings) == "refresh-1"

    deleted = client.delete(f"/api/v1/youtube/channels/{channel_id}")
    assert deleted.status_code == 204
    assert client.get("/api/v1/youtube/channels").json()["total"] == 0


def _completed_render_job(db_session, tmp_path: Path) -> tuple[str, str, Path]:
    project = db_session.scalar(select(Project).where(Project.name == "Proyek YouTube"))
    if project is None:
        raise AssertionError("Proyek belum dibuat")
    video = tmp_path / "render.mp4"
    video.write_bytes(b"video-bytes")
    job = RenderJob(
        organization_id=project.organization_id,
        project_id=project.id,
        mode="L1",
        status="completed",
        output_path=str(video),
    )
    db_session.add(job)
    db_session.commit()
    return project.id, job.id, video


def _wait_upload(client, project_id: str, upload_id: str) -> dict:
    detail: dict = {}
    for _ in range(120):
        items = client.get(f"/api/v1/projects/{project_id}/youtube/uploads").json()["items"]
        detail = next((item for item in items if item["id"] == upload_id), {})
        if detail.get("status") in {"uploaded", "failed"}:
            return detail
        time.sleep(0.05)
    return detail


def test_upload_draft_publish_update_and_delete(
    client, db_session, monkeypatch, test_settings, tmp_path: Path
) -> None:
    channel_id = _connect_channel(client, monkeypatch, test_settings)
    project = client.post("/api/v1/projects", json={"name": "Proyek YouTube"}).json()
    project_id, job_id, video_path = _completed_render_job(db_session, tmp_path)
    assert project["id"] == project_id

    blank = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "   ",
        },
    )
    assert blank.status_code == 422

    public_schedule = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "Jadwal Salah",
            "privacyStatus": "public",
            "scheduledAt": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    )
    assert public_schedule.status_code == 400

    too_many_tags = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "Tag Panjang",
            "tags": [f"{index}" + "x" * 49 for index in range(10)],
        },
    )
    assert too_many_tags.status_code == 400

    created = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "Video Uji",
            "description": "Deskripsi video uji",
            "tags": ["musik", "musik", "uji"],
            "categoryId": "10",
            "privacyStatus": "unlisted",
        },
    )
    assert created.status_code == 201, created.text
    upload = created.json()
    upload_id = upload["id"]
    assert upload["status"] == "draft"
    assert upload["tags"] == ["musik", "uji"]
    assert upload["channelTitle"] == "Channel Uji"
    assert upload["youtubeVideoId"] is None

    updated = client.patch(
        f"/api/v1/projects/{project_id}/youtube/uploads/{upload_id}",
        json={"title": "Video Uji Diperbarui", "privacyStatus": "public"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["title"] == "Video Uji Diperbarui"
    assert updated.json()["privacyStatus"] == "public"

    calls: list[dict] = []

    def fake_upload(access_token, path, metadata, **kwargs):
        calls.append(
            {
                "accessToken": access_token,
                "path": path,
                "metadata": metadata,
            }
        )
        return "vid-123"

    monkeypatch.setattr(youtube_client, "upload_video", fake_upload)
    published = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads/{upload_id}/publish"
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "queued"

    finished = _wait_upload(client, project_id, upload_id)
    assert finished.get("status") == "uploaded", finished
    assert finished["youtubeVideoId"] == "vid-123"
    assert finished["uploadedAt"] is not None
    assert calls and calls[0]["accessToken"] == "access-1"
    assert calls[0]["path"] == video_path
    assert calls[0]["metadata"]["snippet"]["title"] == "Video Uji Diperbarui"
    assert calls[0]["metadata"]["snippet"]["tags"] == ["musik", "uji"]
    assert calls[0]["metadata"]["status"]["privacyStatus"] == "public"

    delete_uploaded = client.delete(
        f"/api/v1/projects/{project_id}/youtube/uploads/{upload_id}"
    )
    assert delete_uploaded.status_code == 400

    draft = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "Draft Hapus",
        },
    ).json()
    assert client.delete(
        f"/api/v1/projects/{project_id}/youtube/uploads/{draft['id']}"
    ).status_code == 204


def test_upload_schedule_cancel_and_failure_retry(
    client, db_session, monkeypatch, test_settings, tmp_path: Path
) -> None:
    channel_id = _connect_channel(client, monkeypatch, test_settings)
    client.post("/api/v1/projects", json={"name": "Proyek YouTube"})
    project_id, job_id, _ = _completed_render_job(db_session, tmp_path)

    scheduled = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "Video Terjadwal",
            "privacyStatus": "private",
            "scheduledAt": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        },
    )
    assert scheduled.status_code == 201, scheduled.text
    scheduled_id = scheduled.json()["id"]
    publish_scheduled = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads/{scheduled_id}/publish"
    )
    assert publish_scheduled.status_code == 200, publish_scheduled.text
    assert publish_scheduled.json()["status"] == "scheduled"
    time.sleep(0.2)
    listed = client.get(f"/api/v1/projects/{project_id}/youtube/uploads").json()["items"]
    assert next(item for item in listed if item["id"] == scheduled_id)["status"] == "scheduled"
    cancelled = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads/{scheduled_id}/cancel"
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "draft"

    def failing_upload(access_token, path, metadata, **kwargs):
        raise youtube_client.YouTubeAPIError("kuota YouTube habis")

    monkeypatch.setattr(youtube_client, "upload_video", failing_upload)
    failing = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "Video Gagal",
        },
    ).json()
    assert client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads/{failing['id']}/publish"
    ).status_code == 200
    failed = _wait_upload(client, project_id, failing["id"])
    assert failed.get("status") == "failed", failed
    assert "kuota YouTube habis" in failed["error"]

    retried = client.patch(
        f"/api/v1/projects/{project_id}/youtube/uploads/{failing['id']}",
        json={"title": "Video Gagal Diperbaiki"},
    )
    assert retried.status_code == 200
    assert retried.json()["status"] == "draft"
    assert retried.json()["error"] is None


def test_analytics_sync_channel_sync_and_token_refresh(
    client, db_session, monkeypatch, test_settings
) -> None:
    channel_id = _connect_channel(client, monkeypatch, test_settings)

    channel = db_session.get(YouTubeChannel, channel_id)
    token = db_session.scalar(select(YouTubeToken).where(YouTubeToken.channel_id == channel_id))
    assert channel is not None and token is not None
    token.token_expires_at = datetime.now(UTC) - timedelta(minutes=5)
    db_session.commit()

    def fake_refresh(refresh_token, settings):
        assert refresh_token == "refresh-1"
        return {"access_token": "access-2", "expires_in": 3600}

    def fake_channel(access_token):
        assert access_token == "access-2"
        return {
            "id": "UC-test-channel",
            "title": "Channel Uji Baru",
            "handle": "@baru",
            "thumbnailUrl": None,
        }

    def fake_analytics(access_token, *, start_date, end_date):
        assert access_token == "access-2"
        assert start_date <= end_date
        return [
            {
                "date": datetime.now(UTC).date(),
                "views": 120,
                "watchTimeMinutes": 42.5,
                "subscribersGained": 3,
                "subscribersLost": 1,
                "raw": {"day": "today"},
            }
        ]

    monkeypatch.setattr(youtube_client, "refresh_access_token", fake_refresh)
    monkeypatch.setattr(youtube_client, "fetch_channel", fake_channel)
    monkeypatch.setattr(youtube_client, "fetch_analytics", fake_analytics)

    synced_channel = client.post(f"/api/v1/youtube/channels/{channel_id}/sync")
    assert synced_channel.status_code == 200, synced_channel.text
    assert synced_channel.json()["title"] == "Channel Uji Baru"
    db_session.refresh(token)
    assert decrypt_token(token.access_token_encrypted, test_settings) == "access-2"

    synced = client.post(
        f"/api/v1/youtube/channels/{channel_id}/analytics/sync", json={"days": 7}
    )
    assert synced.status_code == 200, synced.text
    body = synced.json()
    assert body["synced"] == 1
    assert body["total"] == 1
    metric = body["items"][0]
    assert metric["views"] == 120
    assert metric["watchTimeMinutes"] == 42.5
    assert metric["subscribersGained"] == 3
    assert metric["estimatedRevenueMicros"] is None
    assert metric["impressions"] is None
    assert metric["ctrPercent"] is None

    listed = client.get(f"/api/v1/youtube/channels/{channel_id}/analytics")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1


def test_upload_video_client_uses_resumable_upload(tmp_path: Path) -> None:
    video = tmp_path / "video.mp4"
    video.write_bytes(b"abcdefghij")
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "POST":
            assert request.url.params["uploadType"] == "resumable"
            assert request.headers["x-upload-content-length"] == "10"
            return httpx.Response(
                200,
                headers={"Location": "https://upload.example.test/session/1"},
            )
        assert request.url == "https://upload.example.test/session/1"
        assert request.headers["content-length"] == "10"
        assert request.read() == b"abcdefghij"
        return httpx.Response(200, json={"id": "vid-client"})

    transport = httpx.MockTransport(handler)
    video_id = youtube_client.upload_video(
        "access-token",
        video,
        {
            "snippet": {"title": "Uji", "description": "", "tags": [], "categoryId": "22"},
            "status": {"privacyStatus": "private"},
        },
        transport=transport,
    )
    assert video_id == "vid-client"
    assert len(requests) == 2
    assert requests[0].headers["authorization"] == "Bearer access-token"


def test_upload_crash_recovery_marks_uploading_failed(
    client, db_session, monkeypatch, test_settings, tmp_path: Path
) -> None:
    channel_id = _connect_channel(client, monkeypatch, test_settings)
    client.post("/api/v1/projects", json={"name": "Proyek YouTube"})
    project_id, job_id, _ = _completed_render_job(db_session, tmp_path)
    created = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "Upload Crash",
        },
    ).json()
    upload_id = created["id"]
    upload = db_session.get(YouTubeUpload, upload_id)
    assert upload is not None
    upload.status = "uploading"
    upload.error = None
    db_session.commit()

    recovered = youtube_service.recover_stuck_uploads(db_session)

    assert recovered == 1
    db_session.refresh(upload)
    assert upload.status == "failed"
    assert upload.error


def test_upload_crash_recovery_respects_older_than_seconds(
    client, db_session, monkeypatch, test_settings, tmp_path: Path
) -> None:
    channel_id = _connect_channel(client, monkeypatch, test_settings)
    client.post("/api/v1/projects", json={"name": "Proyek YouTube"})
    project_id, job_id, _ = _completed_render_job(db_session, tmp_path)
    created = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "Upload Umur",
        },
    ).json()
    upload_id = created["id"]
    upload = db_session.get(YouTubeUpload, upload_id)
    assert upload is not None
    upload.status = "uploading"
    db_session.commit()

    assert youtube_service.recover_stuck_uploads(db_session, older_than_seconds=3600) == 0
    db_session.refresh(upload)
    assert upload.status == "uploading"

    upload.updated_at = datetime.now(UTC) - timedelta(hours=2)
    db_session.commit()

    assert youtube_service.recover_stuck_uploads(db_session, older_than_seconds=3600) == 1
    db_session.refresh(upload)
    assert upload.status == "failed"


def test_worker_startup_recovers_stuck_upload(db_engine, test_settings) -> None:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        organization = Organization(name="Org Recovery", slug="org-recovery")
        db.add(organization)
        db.commit()
        channel = YouTubeChannel(
            organization_id=organization.id,
            google_channel_id="UC-recovery",
            title="Channel Recovery",
        )
        db.add(channel)
        db.commit()
        upload = YouTubeUpload(
            channel_id=channel.id,
            project_id=None,
            render_job_id=None,
            title="Upload Stuck",
            status="uploading",
        )
        db.add(upload)
        db.commit()
        upload.updated_at = datetime.now(UTC) - timedelta(minutes=10)
        db.commit()
        upload_id = upload.id

    youtube_queue._worker_thread = None
    youtube_queue._session_factory = None
    youtube_queue._settings = None
    youtube_queue.start_worker(session_factory=factory, settings=test_settings)

    for _ in range(20):
        with factory() as db:
            row = db.get(YouTubeUpload, upload_id)
            if row is not None and row.status == "failed":
                break
        time.sleep(0.05)

    with factory() as db:
        row = db.get(YouTubeUpload, upload_id)
    assert row is not None
    assert row.status == "failed"
    assert row.error



def test_upload_read_timeout_marks_failed(
    client, db_session, monkeypatch, test_settings, tmp_path: Path
) -> None:
    channel_id = _connect_channel(client, monkeypatch, test_settings)
    client.post("/api/v1/projects", json={"name": "Proyek YouTube"})
    project_id, job_id, _ = _completed_render_job(db_session, tmp_path)

    def hanging_upload(access_token, path, metadata, **kwargs):
        raise httpx.ReadTimeout("Read timed out.")

    monkeypatch.setattr(youtube_client, "upload_video", hanging_upload)

    created = client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads",
        json={
            "channelId": channel_id,
            "renderJobId": job_id,
            "title": "Video Timeout",
        },
    ).json()
    assert client.post(
        f"/api/v1/projects/{project_id}/youtube/uploads/{created['id']}/publish"
    ).status_code == 200

    failed = _wait_upload(client, project_id, created["id"])
    assert failed.get("status") == "failed", failed
    assert "timed out" in (failed.get("error") or "").lower()
