"""Render Queue API end-to-end test using real generated media."""

from __future__ import annotations

import math
import struct
import time
import wave
from pathlib import Path

import pytest
from engine.scanner import find_ffmpeg
from fastapi.testclient import TestClient
from PIL import Image


def _write_wav(path: Path, seconds: float = 1.0, rate: int = 22050) -> None:
    frames = int(rate * seconds)
    samples = (
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * index / rate)))
        for index in range(frames)
    )
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"".join(samples))


@pytest.fixture
def media_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "bahan"
    folder.mkdir()
    Image.new("RGB", (320, 240), (30, 100, 200)).save(folder / "cover.png")
    _write_wav(folder / "tone.wav")
    return folder


requires_ffmpeg = pytest.mark.skipif(find_ffmpeg() is None, reason="FFmpeg tidak tersedia")


@requires_ffmpeg
def test_render_job_completes_and_creates_output_file(
    client: TestClient, media_folder: Path
) -> None:
    project = client.post("/api/v1/projects", json={"name": "Proyek Render"}).json()
    project_id = project["id"]

    visual_scan = client.post(
        f"/api/v1/projects/{project_id}/scan",
        json={"folder": str(media_folder), "kind": "visual"},
    )
    assert visual_scan.status_code == 200, visual_scan.text
    audio_scan = client.post(
        f"/api/v1/projects/{project_id}/scan",
        json={"folder": str(media_folder), "kind": "audio"},
    )
    assert audio_scan.status_code == 200, audio_scan.text

    visual_assets = [item for item in visual_scan.json()["assets"] if item["isValid"]]
    audio_assets = [item for item in audio_scan.json()["assets"] if item["isValid"]]
    assert visual_assets and audio_assets

    playlist = client.post(
        f"/api/v1/projects/{project_id}/playlists",
        json={"name": "Playlist Render", "mode": "L4"},
    ).json()
    playlist_id = playlist["id"]

    track_response = client.post(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks",
        json={"assetId": audio_assets[0]["id"]},
    )
    assert track_response.status_code == 201, track_response.text

    timeline_response = client.post(
        f"/api/v1/projects/{project_id}/timeline/plan",
        json={"playlistId": playlist_id, "mode": "L4"},
    )
    assert timeline_response.status_code == 200, timeline_response.text
    assert timeline_response.json()["clipCount"] >= 1

    job_response = client.post(
        f"/api/v1/projects/{project_id}/render-jobs",
        json={"name": "Render Uji", "mode": "L4"},
    )
    assert job_response.status_code == 201, job_response.text
    job_id = job_response.json()["id"]

    final_status = None
    detail_response = None
    for _ in range(100):
        detail_response = client.get(f"/api/v1/projects/{project_id}/render-jobs/{job_id}")
        assert detail_response.status_code == 200, detail_response.text
        final_status = detail_response.json()["status"]
        if final_status in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.2)

    assert final_status == "completed", detail_response.text if detail_response else ""
    output_path = Path(detail_response.json()["outputPath"])
    assert output_path.is_file()
    assert output_path.stat().st_size > 0
