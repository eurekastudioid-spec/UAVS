"""PHASE 11 tests: batch render, logo overlay, and stuck job recovery."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from backend.tests.test_audio_api import make_wav
from backend.tests.test_phase10_integration import (
    _decodes,
    _media_folder,
    _setup_project,
    _wait_for_job,
    requires_ffmpeg,
)
from engine.scanner import find_ffmpeg
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.identity import Organization
from app.models.lyrics import Overlay
from app.models.projects import Project
from app.models.render import RenderBatch, RenderJob, RenderLog
from app.services import licenses
from app.services import render as render_service


def _assets(client: TestClient, project_id: str) -> list[dict]:
    response = client.get(f"/api/v1/projects/{project_id}/assets")
    assert response.status_code == 200, response.text
    return response.json()["items"]


def _extract_frame(video: Path, frame_path: Path) -> Image.Image:
    ffmpeg = find_ffmpeg()
    assert ffmpeg is not None
    result = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-ss",
            "0.1",
            "-i",
            str(video),
            "-frames:v",
            "1",
            str(frame_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return Image.open(frame_path).convert("RGB")


def test_overlay_crud_and_asset_validation(client: TestClient, tmp_path: Path) -> None:
    folder = _media_folder(tmp_path)
    project_id = _setup_project(client, folder, "L1")
    assets = _assets(client, project_id)
    image_id = next(item["id"] for item in assets if item["kind"] == "visual")
    audio_id = next(item["id"] for item in assets if item["kind"] == "audio")

    rejected = client.post(
        f"/api/v1/projects/{project_id}/overlays",
        json={"name": "Logo", "assetId": audio_id},
    )
    assert rejected.status_code == 400, rejected.text

    created = client.post(
        f"/api/v1/projects/{project_id}/overlays",
        json={
            "name": "Logo Studio",
            "assetId": image_id,
            "config": {"position": "bottom-left", "widthPercent": 20, "opacity": 0.8},
        },
    )
    assert created.status_code == 201, created.text
    overlay = created.json()
    assert overlay["kind"] == "image"
    assert overlay["enabled"] is True
    assert overlay["config"]["position"] == "bottom-left"
    assert overlay["config"]["widthPercent"] == 20
    assert overlay["config"]["marginPercent"] == 2

    listed = client.get(f"/api/v1/projects/{project_id}/overlays")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    updated = client.patch(
        f"/api/v1/projects/{project_id}/overlays/{overlay['id']}",
        json={"enabled": False, "config": {"position": "center", "opacity": 0.5}},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["enabled"] is False
    assert updated.json()["config"]["position"] == "center"
    assert updated.json()["config"]["widthPercent"] == 15

    invalid = client.patch(
        f"/api/v1/projects/{project_id}/overlays/{overlay['id']}",
        json={"config": {"position": "tidak-ada"}},
    )
    assert invalid.status_code == 422

    missing = client.patch(
        f"/api/v1/projects/{project_id}/overlays/tidak-ada", json={"enabled": True}
    )
    assert missing.status_code == 404

    deleted = client.delete(f"/api/v1/projects/{project_id}/overlays/{overlay['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/projects/{project_id}/overlays").json()["total"] == 0


@requires_ffmpeg
def test_logo_overlay_is_burned_into_render(client: TestClient, tmp_path: Path) -> None:
    folder = tmp_path / "media"
    folder.mkdir()
    Image.new("RGB", (160, 90), (255, 255, 255)).save(folder / "putih.png")
    Image.new("RGB", (40, 20), (255, 0, 0)).save(folder / "logo.png")
    make_wav(folder / "tone.wav", duration=0.6)
    project = client.post("/api/v1/projects", json={"name": "Proyek Overlay"})
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]
    for kind in ("visual", "audio"):
        scan = client.post(
            f"/api/v1/projects/{project_id}/scan",
            json={"folder": str(folder), "kind": kind},
        )
        assert scan.status_code == 200, scan.text
    assets = _assets(client, project_id)
    white_id = next(item["id"] for item in assets if item["filename"] == "putih.png")
    logo_id = next(item["id"] for item in assets if item["filename"] == "logo.png")
    audio_id = next(item["id"] for item in assets if item["kind"] == "audio")
    playlist = client.post(
        f"/api/v1/projects/{project_id}/playlists",
        json={"name": "Playlist Utama", "mode": "L1"},
    )
    assert playlist.status_code == 201, playlist.text
    playlist_id = playlist.json()["id"]
    # Pin the white image as the only visual so the red logo is not used as background.
    assignment = client.post(
        f"/api/v1/projects/{project_id}/visual-assignments",
        json={"assetId": white_id, "playlistId": playlist_id},
    )
    assert assignment.status_code == 201, assignment.text
    track = client.post(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks",
        json={"assetId": audio_id},
    )
    assert track.status_code == 201, track.text
    planned = client.post(
        f"/api/v1/projects/{project_id}/timeline/plan",
        json={"playlistId": playlist_id, "mode": "L1"},
    )
    assert planned.status_code == 200, planned.text

    overlay = client.post(
        f"/api/v1/projects/{project_id}/overlays",
        json={
            "name": "Logo Merah",
            "assetId": logo_id,
            "config": {
                "position": "top-left",
                "widthPercent": 25,
                "opacity": 1.0,
                "marginPercent": 0,
            },
        },
    )
    assert overlay.status_code == 201, overlay.text
    overlay_id = overlay.json()["id"]

    job = client.post(
        f"/api/v1/projects/{project_id}/render-jobs",
        json={
            "mode": "L1",
            "settings": {"width": 160, "height": 90, "fps": 24, "encoder": "cpu"},
        },
    )
    assert job.status_code == 201, job.text
    detail = _wait_for_job(client, project_id, job.json()["id"])
    assert detail["status"] == "completed", detail
    output = Path(detail["outputPath"])
    assert _decodes(output)

    frame = _extract_frame(output, tmp_path / "frame-logo.png")
    corner = frame.getpixel((10, 10))
    assert corner[0] > 180 and corner[1] < 100 and corner[2] < 100, corner
    background = frame.getpixel((120, 70))
    assert background[0] > 180 and background[1] > 180 and background[2] > 180, background

    # Disabling the overlay removes the logo from the next render.
    disabled = client.patch(
        f"/api/v1/projects/{project_id}/overlays/{overlay_id}", json={"enabled": False}
    )
    assert disabled.status_code == 200, disabled.text
    job2 = client.post(
        f"/api/v1/projects/{project_id}/render-jobs",
        json={
            "mode": "L1",
            "settings": {"width": 160, "height": 90, "fps": 24, "encoder": "cpu"},
        },
    )
    assert job2.status_code == 201, job2.text
    detail2 = _wait_for_job(client, project_id, job2.json()["id"])
    assert detail2["status"] == "completed", detail2
    frame2 = _extract_frame(Path(detail2["outputPath"]), tmp_path / "frame-no-logo.png")
    plain = frame2.getpixel((10, 10))
    assert plain[0] > 180 and plain[1] > 180 and plain[2] > 180, plain


@requires_ffmpeg
def test_batch_render_creates_jobs_and_completes(client: TestClient, tmp_path: Path) -> None:
    folder = _media_folder(tmp_path)
    project_id = _setup_project(client, folder, "L1")

    invalid = client.post(
        f"/api/v1/projects/{project_id}/render-batches", json={"modes": ["L9"]}
    )
    assert invalid.status_code == 422

    created = client.post(
        f"/api/v1/projects/{project_id}/render-batches",
        json={
            "name": "Batch Uji",
            "modes": ["L1", "L2"],
            "settings": {"width": 160, "height": 90, "fps": 24, "encoder": "cpu"},
        },
    )
    assert created.status_code == 201, created.text
    batch = created.json()
    assert batch["name"] == "Batch Uji"
    assert batch["totalJobs"] == 2
    assert [job["mode"] for job in batch["jobs"]] == ["L1", "L2"]
    assert all(job["batchId"] == batch["id"] for job in batch["jobs"])
    assert all(job["settings"]["width"] == 160 for job in batch["jobs"])

    for job in batch["jobs"]:
        detail = _wait_for_job(client, project_id, job["id"])
        assert detail["status"] == "completed", detail
        assert _decodes(Path(detail["outputPath"]))

    final = client.get(f"/api/v1/projects/{project_id}/render-batches/{batch['id']}")
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "completed"
    assert final.json()["startedAt"] is not None
    assert final.json()["completedAt"] is not None

    listed = client.get(f"/api/v1/projects/{project_id}/render-batches")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == batch["id"]

    missing = client.get(f"/api/v1/projects/{project_id}/render-batches/tidak-ada")
    assert missing.status_code == 404


def test_render_limit_counts_batch_size(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": "batchlimit@studio.test",
            "password": "rahasia123",
            "displayName": "Pemilik",
            "organizationName": "Studio Limit",
        },
    )
    assert registered.status_code == 201, registered.text
    organization = db_session.get(Organization, registered.json()["organization"]["id"])
    assert organization is not None
    # Trial uses the Pro plan: 500 renders per month.
    licenses.enforce_limit(db_session, organization, "renders", test_settings, count=500)
    with pytest.raises(licenses.LicenseLimitError):
        licenses.enforce_limit(db_session, organization, "renders", test_settings, count=501)


def test_recover_stuck_jobs_and_requeue_pending(
    client: TestClient, db_session: Session
) -> None:
    project = client.post("/api/v1/projects", json={"name": "Proyek Pulih"}).json()
    project_row = db_session.get(Project, project["id"])
    assert project_row is not None
    batch = RenderBatch(
        organization_id=project_row.organization_id,
        project_id=project["id"],
        name="Batch Macet",
        status="running",
        total_jobs=1,
    )
    db_session.add(batch)
    db_session.flush()
    running = RenderJob(
        organization_id=project_row.organization_id,
        project_id=project["id"],
        batch_id=batch.id,
        mode="L1",
        status="running",
        settings={},
        started_at=datetime.now(UTC),
    )
    queued = RenderJob(
        organization_id=project_row.organization_id,
        project_id=project["id"],
        mode="L2",
        status="queued",
        settings={},
    )
    db_session.add_all([running, queued])
    db_session.commit()
    db_session.refresh(running)
    db_session.refresh(queued)

    # A fresh job is not touched when a minimum age is requested.
    assert render_service.recover_stuck_render_jobs(db_session, older_than_seconds=3600) == 0
    assert render_service.recover_stuck_render_jobs(db_session) == 1

    db_session.expire_all()
    recovered = db_session.get(RenderJob, running.id)
    assert recovered is not None
    assert recovered.status == "failed"
    assert recovered.error is not None and "Backend berhenti" in recovered.error
    assert recovered.completed_at is not None
    logs = list(db_session.scalars(select(RenderLog).where(RenderLog.job_id == running.id)).all())
    assert any("Backend berhenti" in item.message for item in logs)
    batch_row = db_session.get(RenderBatch, batch.id)
    assert batch_row is not None
    assert batch_row.status == "failed"
    assert batch_row.completed_at is not None

    pending = render_service.requeue_pending_jobs(db_session)
    assert queued.id in pending
    assert running.id not in pending


def test_render_spec_includes_overlay_asset(
    client: TestClient, db_session: Session, test_settings: Settings, tmp_path: Path
) -> None:
    folder = _media_folder(tmp_path)
    project_id = _setup_project(client, folder, "L1")
    image_id = next(item["id"] for item in _assets(client, project_id) if item["kind"] == "visual")
    overlay = client.post(
        f"/api/v1/projects/{project_id}/overlays",
        json={"name": "Logo", "assetId": image_id},
    )
    assert overlay.status_code == 201, overlay.text
    project_row = db_session.get(Project, project_id)
    assert project_row is not None
    organization = db_session.get(Organization, project_row.organization_id)
    assert organization is not None
    job = RenderJob(
        organization_id=organization.id,
        project_id=project_id,
        mode="L1",
        status="queued",
        settings={"width": 160, "height": 90, "fps": 24, "encoder": "cpu"},
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    spec = render_service.get_render_spec(db_session, organization, project_row, job.id, test_settings)
    command = " ".join(spec["command"])
    assert "overlay=" in command
    assert "colorchannelmixer=aa=" in command
    assert image_id in {item["assetId"] for item in spec["assets"]}
    stored = db_session.scalars(select(Overlay).where(Overlay.project_id == project_id)).all()
    assert len(stored) == 1


def test_watchdog_fails_stalled_ffmpeg_process() -> None:
    done = threading.Event()
    result: dict[str, str] = {}

    def run() -> None:
        status, error = render_service._execute_ffmpeg(
            "job-stall-test",
            [sys.executable, "-c", "import time; time.sleep(60)"],
            10.0,
        )
        result["status"] = status
        result["error"] = error
        done.set()

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    deadline = time.monotonic() + 5
    while "job-stall-test" not in render_service._HEARTBEATS and time.monotonic() < deadline:
        time.sleep(0.01)
    assert "job-stall-test" in render_service._HEARTBEATS

    # A fresh heartbeat is left alone.
    assert render_service.check_stalled_jobs(0.5) == []

    # An old heartbeat makes the watchdog stop the process and fail the attempt.
    with render_service._LOCK:
        render_service._HEARTBEATS["job-stall-test"] = time.monotonic() - 10
    assert render_service.check_stalled_jobs(0.5) == ["job-stall-test"]
    assert done.wait(timeout=10)
    worker.join(timeout=2)
    assert result["status"] == "failed"
    assert "macet" in result["error"]
    assert "job-stall-test" not in render_service._PROCESSES
    assert "job-stall-test" not in render_service._HEARTBEATS
    assert "job-stall-test" not in render_service.STALLED
