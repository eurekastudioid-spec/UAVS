"""Hybrid worker device API tests (PHASE 8)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.render import RenderJob
from app.services import render as render_service


def _fake_ffprobe(tmp_path: Path) -> Path:
    if os.name != "posix":
        pytest.skip("Skrip ffprobe palsu hanya berjalan di POSIX")
    script = tmp_path / "ffprobe"
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        "with open(sys.argv[-1], 'rb') as handle:\n"
        "    head = handle.read(16)\n"
        "if head.startswith(b'VALID'):\n"
        "    print(json.dumps({'streams': [{'codec_type': 'video', 'codec_name': 'h264', "
        "'width': 640, 'height': 360}], 'format': {'duration': '1.500000'}}))\n"
        "    sys.exit(0)\n"
        "print('Invalid data found when processing input', file=sys.stderr)\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return script


def _render_command(
    client: TestClient, db_session: Session
) -> tuple[str, str, str, str, str]:
    registered = client.post(
        "/api/v1/devices/register",
        json={"name": "Desktop Agent", "fingerprint": "fp-upload", "platform": "windows"},
    ).json()
    device_id = registered["device"]["id"]
    token = registered["deviceToken"]
    organization_id = registered["device"]["organizationId"]
    project = client.post("/api/v1/projects", json={"name": "Proyek Hybrid"}).json()
    job = RenderJob(
        organization_id=organization_id,
        project_id=project["id"],
        device_id=device_id,
        mode="L4",
        status="running",
        settings={},
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    command = client.post(
        f"/api/v1/devices/{device_id}/commands",
        json={
            "commandType": "render",
            "payload": {"jobId": job.id, "projectId": project["id"], "mode": "L4"},
        },
    ).json()
    return device_id, token, project["id"], job.id, command["id"]


def test_device_registration_heartbeat_and_command_queue(client: TestClient) -> None:
    registered = client.post(
        "/api/v1/devices/register",
        json={"name": "Desktop Agent", "fingerprint": "fp-1", "platform": "windows"},
    )
    assert registered.status_code == 201, registered.text
    payload = registered.json()
    device_id = payload["device"]["id"]
    token = payload["deviceToken"]
    assert payload["device"]["status"] == "active"

    listed = client.get("/api/v1/devices")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    heartbeat = client.post(
        f"/api/v1/devices/{device_id}/heartbeat",
        headers={"X-Device-Token": token},
        json={"appVersion": "1.0.0"},
    )
    assert heartbeat.status_code == 200
    assert heartbeat.json()["appVersion"] == "1.0.0"
    assert heartbeat.json()["lastSeenAt"] is not None

    unauthorized = client.post(
        f"/api/v1/devices/{device_id}/heartbeat",
        headers={"X-Device-Token": "salah"},
        json={},
    )
    assert unauthorized.status_code == 401

    command = client.post(
        f"/api/v1/devices/{device_id}/commands",
        json={"commandType": "render", "payload": {"jobId": "job-1"}},
    )
    assert command.status_code == 201, command.text
    command_id = command.json()["id"]
    assert command.json()["status"] == "pending"

    polled = client.get(
        f"/api/v1/devices/{device_id}/commands",
        headers={"X-Device-Token": token},
        params={"status": "pending"},
    )
    assert polled.status_code == 200
    assert [item["id"] for item in polled.json()] == [command_id]

    result = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/result",
        headers={"X-Device-Token": token},
        json={"status": "succeeded", "progress": 100, "result": {"output": "ok"}},
    )
    assert result.status_code == 200
    assert result.json()["status"] == "succeeded"
    assert result.json()["progress"] == 100

    revoked = client.delete(f"/api/v1/devices/{device_id}")
    assert revoked.status_code == 204
    gone = client.get(f"/api/v1/devices/{device_id}")
    assert gone.status_code == 200
    assert gone.json()["status"] == "revoked"


def test_command_output_upload_validates_and_rejects_reupload(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    test_settings.ffprobe_path = str(_fake_ffprobe(tmp_path))
    device_id, token, project_id, job_id, command_id = _render_command(client, db_session)
    headers = {"X-Device-Token": token, "Content-Type": "application/octet-stream"}

    uploaded = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/output",
        headers=headers,
        content=b"VALID-VIDEO-BYTES",
    )
    assert uploaded.status_code == 200, uploaded.text
    payload = uploaded.json()
    target = test_settings.render_output_dir / project_id / job_id / f"{job_id}.mp4"
    assert payload["outputPath"] == str(target)
    assert payload["size"] == len(b"VALID-VIDEO-BYTES")
    assert payload["duration"] == 1.5
    assert payload["videoCodec"] == "h264"
    assert target.read_bytes() == b"VALID-VIDEO-BYTES"
    assert not list(target.parent.glob("*.part"))
    db_session.expire_all()
    job = db_session.get(RenderJob, job_id)
    assert job is not None and job.output_path == str(target)

    finished = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/result",
        headers={"X-Device-Token": token},
        json={
            "status": "succeeded",
            "progress": 100,
            "result": {"outputPath": str(target)},
        },
    )
    assert finished.status_code == 200, finished.text

    again = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/output",
        headers=headers,
        content=b"VALID-NEW-BYTES",
    )
    assert again.status_code == 409
    assert target.read_bytes() == b"VALID-VIDEO-BYTES"


def test_command_output_upload_rejects_cancelled_job(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    test_settings.ffprobe_path = str(_fake_ffprobe(tmp_path))
    device_id, token, project_id, job_id, command_id = _render_command(client, db_session)
    job = db_session.get(RenderJob, job_id)
    assert job is not None
    job.status = "cancelled"
    db_session.commit()

    response = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/output",
        headers={"X-Device-Token": token, "Content-Type": "application/octet-stream"},
        content=b"VALID-VIDEO-BYTES",
    )
    assert response.status_code == 409
    assert not (test_settings.render_output_dir / project_id / job_id / f"{job_id}.mp4").exists()


def test_command_output_upload_rejects_too_large(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    test_settings.ffprobe_path = str(_fake_ffprobe(tmp_path))
    test_settings.render_output_max_bytes = 8
    device_id, token, project_id, job_id, command_id = _render_command(client, db_session)

    response = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/output",
        headers={"X-Device-Token": token, "Content-Type": "application/octet-stream"},
        content=b"VALID-TOO-LONG",
    )
    assert response.status_code == 413
    target = test_settings.render_output_dir / project_id / job_id / f"{job_id}.mp4"
    assert not target.exists()
    db_session.expire_all()
    job = db_session.get(RenderJob, job_id)
    assert job is not None and job.output_path is None


def test_command_output_upload_rejects_invalid_video(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    test_settings.ffprobe_path = str(_fake_ffprobe(tmp_path))
    device_id, token, project_id, job_id, command_id = _render_command(client, db_session)

    response = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/output",
        headers={"X-Device-Token": token, "Content-Type": "application/octet-stream"},
        content=b"NOT-A-VIDEO",
    )
    assert response.status_code == 422
    output_dir = test_settings.render_output_dir / project_id / job_id
    assert not (output_dir / f"{job_id}.mp4").exists()
    assert not list(output_dir.glob("*.part"))
    db_session.expire_all()
    job = db_session.get(RenderJob, job_id)
    assert job is not None and job.output_path is None


def test_cleanup_stale_upload_parts(test_settings: Settings) -> None:
    output_dir = test_settings.render_output_dir / "proyek-1" / "job-1"
    output_dir.mkdir(parents=True)
    stale = output_dir / "job-1.deadbeef.part"
    stale.write_bytes(b"partial")
    keep = output_dir / "job-1.mp4"
    keep.write_bytes(b"done")
    other = test_settings.render_output_dir / "catatan.txt"
    other.write_text("x", encoding="utf-8")

    assert render_service.cleanup_stale_upload_parts(test_settings) == 1
    assert not stale.exists()
    assert keep.read_bytes() == b"done"
    assert other.read_text(encoding="utf-8") == "x"

    assert render_service.cleanup_stale_upload_parts(test_settings) == 0

    missing = Settings(
        render_output_dir=test_settings.render_output_dir / "tidak-ada",
        google_oauth_client_id="test-client-id",
        google_oauth_client_secret="test-client-secret",
        google_oauth_redirect_uri="http://testserver/api/v1/youtube/oauth/callback",
        youtube_token_key="test-token-key",
    )
    assert render_service.cleanup_stale_upload_parts(missing) == 0


def test_command_output_upload_requires_ffprobe(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    test_settings.ffprobe_path = str(tmp_path / "missing-ffprobe")
    device_id, token, project_id, job_id, command_id = _render_command(client, db_session)

    response = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/output",
        headers={"X-Device-Token": token, "Content-Type": "application/octet-stream"},
        content=b"VALID-VIDEO-BYTES",
    )
    assert response.status_code == 503
    assert not (test_settings.render_output_dir / project_id / job_id / f"{job_id}.mp4").exists()
