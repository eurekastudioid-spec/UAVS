"""PHASE 10 integration tests: full pipeline, render config, encoder fallback, release checks."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest
from backend.tests.test_audio_api import make_wav
from engine.scanner import find_ffmpeg
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models.projects import Project
from app.models.render import RenderJob, RenderLog
from app.services import render as render_service

requires_ffmpeg = pytest.mark.skipif(find_ffmpeg() is None, reason="FFmpeg tidak tersedia")


def _media_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "bahan"
    folder.mkdir()
    Image.new("RGB", (160, 90), (30, 100, 200)).save(folder / "satu.png")
    Image.new("RGB", (160, 90), (200, 80, 30)).save(folder / "dua.png")
    make_wav(folder / "tone.wav", duration=0.6)
    return folder


def _setup_project(client: TestClient, folder: Path, mode: str, headers: dict | None = None) -> str:
    headers = headers or {}
    project = client.post("/api/v1/projects", json={"name": f"Proyek {mode}"}, headers=headers)
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]
    for kind in ("visual", "audio"):
        scan = client.post(
            f"/api/v1/projects/{project_id}/scan",
            json={"folder": str(folder), "kind": kind},
            headers=headers,
        )
        assert scan.status_code == 200, scan.text
        assert any(item["isValid"] for item in scan.json()["assets"]), scan.text
    audio_assets = client.get(f"/api/v1/projects/{project_id}/assets", headers=headers).json()
    audio_id = next(
        item["id"] for item in audio_assets["items"] if item["kind"] == "audio" and item["isValid"]
    )
    playlist = client.post(
        f"/api/v1/projects/{project_id}/playlists",
        json={"name": "Playlist Utama", "mode": mode},
        headers=headers,
    )
    assert playlist.status_code == 201, playlist.text
    playlist_id = playlist.json()["id"]
    track = client.post(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks",
        json={"assetId": audio_id},
        headers=headers,
    )
    assert track.status_code == 201, track.text
    planned = client.post(
        f"/api/v1/projects/{project_id}/timeline/plan",
        json={"playlistId": playlist_id, "mode": mode},
        headers=headers,
    )
    assert planned.status_code == 200, planned.text
    assert planned.json()["clipCount"] >= 2
    return project_id


def _wait_for_job(client: TestClient, project_id: str, job_id: str, headers: dict | None = None) -> dict:
    detail: dict = {}
    for _ in range(200):
        response = client.get(
            f"/api/v1/projects/{project_id}/render-jobs/{job_id}", headers=headers or {}
        )
        assert response.status_code == 200, response.text
        detail = response.json()
        if detail["status"] in {"completed", "failed", "cancelled"}:
            return detail
        time.sleep(0.2)
    return detail


def _decodes(path: Path) -> bool:
    ffmpeg = find_ffmpeg()
    assert ffmpeg is not None
    result = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0 and "Invalid data" not in result.stderr


@requires_ffmpeg
def test_all_logic_modes_render_valid_video(client: TestClient, tmp_path: Path) -> None:
    folder = _media_folder(tmp_path)
    for mode in ("L1", "L2", "L3", "L4"):
        project_id = _setup_project(client, folder, mode)
        response = client.post(
            f"/api/v1/projects/{project_id}/render-jobs",
            json={
                "name": f"Render {mode}",
                "mode": mode,
                "settings": {"width": 160, "height": 90, "fps": 24, "encoder": "cpu"},
            },
        )
        assert response.status_code == 201, response.text
        job_id = response.json()["id"]
        detail = _wait_for_job(client, project_id, job_id)
        assert detail["status"] == "completed", f"{mode}: {detail}"
        output_path = Path(detail["outputPath"])
        assert output_path.is_file() and output_path.stat().st_size > 0
        assert _decodes(output_path), f"Output {mode} bukan video yang valid"
        logs = client.get(f"/api/v1/projects/{project_id}/render-jobs/{job_id}/logs").json()
        messages = " ".join(item["message"] for item in logs["items"])
        assert "libx264" in messages


@requires_ffmpeg
def test_render_job_uses_project_config_defaults(client: TestClient, tmp_path: Path) -> None:
    folder = _media_folder(tmp_path)
    project_id = _setup_project(client, folder, "L1")
    detail = client.get(f"/api/v1/projects/{project_id}").json()
    config = detail["config"]
    config["render"].update(
        {
            "resolution": "720p",
            "fps": 25,
            "videoCodec": "h264",
            "encoder": "cpu",
            "bitrateKbps": 1200,
            "audioBitrateKbps": 96,
        }
    )
    saved = client.put(f"/api/v1/projects/{project_id}/config", json=config)
    assert saved.status_code == 200, saved.text

    job = client.post(
        f"/api/v1/projects/{project_id}/render-jobs",
        json={"name": "Pakai Config", "mode": "L1"},
    )
    assert job.status_code == 201, job.text
    settings = job.json()["settings"]
    assert settings["width"] == 1280
    assert settings["height"] == 720
    assert settings["fps"] == 25
    assert settings["encoder"] == "cpu"
    assert settings["bitrateKbps"] == 1200
    assert settings["audioBitrateKbps"] == 96

    # Payload settings still override the project defaults.
    override = client.post(
        f"/api/v1/projects/{project_id}/render-jobs",
        json={"mode": "L1", "settings": {"width": 160, "height": 90, "fps": 24}},
    )
    assert override.status_code == 201, override.text
    assert override.json()["settings"]["width"] == 160
    assert override.json()["settings"]["encoder"] == "cpu"
    for job_id in (job.json()["id"], override.json()["id"]):
        final = _wait_for_job(client, project_id, job_id)
        assert final["status"] == "completed", final


def test_encoder_candidates_and_detection_order(monkeypatch: pytest.MonkeyPatch) -> None:
    assert render_service.encoder_candidates("auto", "h264") == (
        "h264_nvenc",
        "h264_qsv",
        "h264_amf",
        "libx264",
    )
    assert render_service.encoder_candidates("auto", "h265") == (
        "hevc_nvenc",
        "hevc_qsv",
        "hevc_amf",
        "libx265",
    )
    assert render_service.encoder_candidates("nvenc", "h264") == ("h264_nvenc", "libx264")
    assert render_service.encoder_candidates("cpu", "h264") == ("libx264",)
    assert render_service.encoder_candidates("tidak-ada", "h265") == ("libx265",)

    monkeypatch.setattr(render_service, "_probe_encoder", lambda ffmpeg, candidate: True)
    assert render_service.detect_video_encoder("/ffmpeg-palsu", "auto", "h264") == "h264_nvenc"
    monkeypatch.setattr(
        render_service,
        "_probe_encoder",
        lambda ffmpeg, candidate: candidate == "libx264",
    )
    assert render_service.detect_video_encoder("/ffmpeg-palsu", "auto", "h264") == "libx264"
    assert render_service.detect_video_encoder("/ffmpeg-palsu", "nvenc", "h264") == "libx264"
    monkeypatch.setattr(render_service, "_probe_encoder", lambda ffmpeg, candidate: False)
    with pytest.raises(render_service.RenderServiceError):
        render_service.detect_video_encoder("/ffmpeg-palsu", "auto", "h265")


@requires_ffmpeg
@pytest.mark.skipif(os.name != "posix", reason="Skrip ffmpeg palsu hanya berjalan di POSIX")
def test_gpu_encoder_failure_falls_back_to_cpu(
    client: TestClient, tmp_path: Path, test_settings: Settings
) -> None:
    fake = tmp_path / "ffmpeg-palsu"
    fake.write_text(
        f"#!{sys.executable}\n"
        "import pathlib, sys\n"
        "args = sys.argv[1:]\n"
        "if '-encoders' in args:\n"
        "    print('h264_nvenc h264_qsv h264_amf libx264')\n"
        "    sys.exit(0)\n"
        "encoder = args[args.index('-c:v') + 1] if '-c:v' in args else ''\n"
        "if '-frames:v' in args:\n"
        "    sys.exit(0 if encoder == 'h264_nvenc' else 1)\n"
        "if encoder == 'h264_nvenc':\n"
        "    print('nvenc init failed', file=sys.stderr)\n"
        "    sys.exit(1)\n"
        "pathlib.Path(args[-1]).write_bytes(b'VALID-RENDER')\n"
        "print('time=00:00:00.20', file=sys.stderr)\n"
        "sys.exit(0)\n",
        encoding="utf-8",
    )
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    folder = _media_folder(tmp_path)
    project_id = _setup_project(client, folder, "L1")
    # Use the fake binary only for rendering; asset scanning uses real FFmpeg.
    test_settings.ffmpeg_path = str(fake)
    render_service._probe_encoder.cache_clear()
    created = client.post(
        f"/api/v1/projects/{project_id}/render-jobs",
        json={
            "mode": "L1",
            "settings": {"width": 160, "height": 90, "fps": 24, "encoder": "nvenc"},
        },
    )
    assert created.status_code == 201, created.text
    job_id = created.json()["id"]
    # Probe lies that nvenc works; the real render must fail over to libx264.
    detail = _wait_for_job(client, project_id, job_id)
    assert detail["status"] == "completed", detail
    assert Path(detail["outputPath"]).read_bytes() == b"VALID-RENDER"
    logs = client.get(f"/api/v1/projects/{project_id}/render-jobs/{job_id}/logs").json()
    messages = [item["message"] for item in logs["items"]]
    assert any("fallback ke libx264" in message for message in messages), messages


def test_mark_job_failed_sets_error_and_log(
    client: TestClient, db_session: Session, db_engine
) -> None:
    project = client.post("/api/v1/projects", json={"name": "Proyek Gagal"}).json()
    project_row = db_session.get(Project, project["id"])
    assert project_row is not None
    job = RenderJob(
        organization_id=project_row.organization_id,
        project_id=project["id"],
        mode="L1",
        status="running",
        settings={},
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    render_service.mark_job_failed(job.id, "boom dari worker", session_factory=factory)

    db_session.expire_all()
    updated = db_session.get(RenderJob, job.id)
    assert updated is not None
    assert updated.status == "failed"
    assert updated.error == "boom dari worker"
    assert updated.completed_at is not None
    logs = list(db_session.scalars(select(RenderLog).where(RenderLog.job_id == job.id)).all())
    assert any("boom dari worker" in item.message for item in logs)


@requires_ffmpeg
def test_authenticated_full_journey_and_logout(client: TestClient, tmp_path: Path) -> None:
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": "phase10@studio.test",
            "password": "rahasia123",
            "displayName": "Pemilik",
            "organizationName": "Studio Phase 10",
        },
    )
    assert registered.status_code == 201, registered.text
    token = registered.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    folder = _media_folder(tmp_path)
    project_id = _setup_project(client, folder, "L1", headers=headers)
    job = client.post(
        f"/api/v1/projects/{project_id}/render-jobs",
        json={"name": "Journey", "mode": "L1", "settings": {"width": 160, "height": 90, "fps": 24}},
        headers=headers,
    )
    assert job.status_code == 201, job.text
    detail = _wait_for_job(client, project_id, job.json()["id"], headers=headers)
    assert detail["status"] == "completed", detail

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["license"]["usage"]["rendersThisMonth"] == 1
    assert me.json()["license"]["usage"]["projects"] == 1

    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    assert client.get("/api/v1/projects", headers=headers).status_code == 401
