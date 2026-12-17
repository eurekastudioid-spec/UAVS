"""Visual Studio API and render integration tests (PHASE 5)."""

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

requires_ffmpeg = pytest.mark.skipif(find_ffmpeg() is None, reason="FFmpeg tidak tersedia")


def _write_wav(path: Path, seconds: float = 0.6, rate: int = 22050) -> None:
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


def test_visual_settings_roundtrip_and_validation(client: TestClient) -> None:
    project = client.post("/api/v1/projects", json={"name": "Proyek Visual"}).json()
    project_id = project["id"]

    defaults = client.get(f"/api/v1/projects/{project_id}/visual-settings")
    assert defaults.status_code == 200, defaults.text
    assert defaults.json()["camera"] == "none"
    assert defaults.json()["visualizer"] == "off"

    payload = {
        "camera": "ken-burns",
        "cameraStrength": 1.25,
        "brightness": 0.05,
        "contrast": 1.1,
        "saturation": 1.2,
        "transition": "fade",
        "transitionDuration": 0.3,
        "loopVideos": True,
        "visualizer": "waveform",
        "visualizerColor": "#f97316",
        "visualizerPosition": "bottom",
        "visualizerOpacity": 0.8,
    }
    saved = client.put(f"/api/v1/projects/{project_id}/visual-settings", json=payload)
    assert saved.status_code == 200, saved.text
    assert saved.json() == payload

    fetched = client.get(f"/api/v1/projects/{project_id}/visual-settings")
    assert fetched.status_code == 200
    assert fetched.json() == payload

    bad_camera = client.put(
        f"/api/v1/projects/{project_id}/visual-settings",
        json={**payload, "camera": "spin"},
    )
    assert bad_camera.status_code == 422

    bad_color = client.put(
        f"/api/v1/projects/{project_id}/visual-settings",
        json={**payload, "visualizerColor": "blue"},
    )
    assert bad_color.status_code == 422

    extra_field = client.put(
        f"/api/v1/projects/{project_id}/visual-settings",
        json={**payload, "unknown": 1},
    )
    assert extra_field.status_code == 422


@requires_ffmpeg
@pytest.mark.parametrize("visualizer", ["waveform", "bars", "spectrum"])
def test_render_applies_visual_effects(
    client: TestClient, tmp_path: Path, visualizer: str
) -> None:
    folder = tmp_path / "bahan"
    folder.mkdir()
    Image.new("RGB", (320, 240), (30, 100, 200)).save(folder / "cover.png")
    _write_wav(folder / "tone.wav")

    project = client.post("/api/v1/projects", json={"name": "Render Visual"}).json()
    project_id = project["id"]

    visual_scan = client.post(
        f"/api/v1/projects/{project_id}/scan",
        json={"folder": str(folder), "kind": "visual"},
    )
    assert visual_scan.status_code == 200, visual_scan.text
    audio_scan = client.post(
        f"/api/v1/projects/{project_id}/scan",
        json={"folder": str(folder), "kind": "audio"},
    )
    assert audio_scan.status_code == 200, audio_scan.text
    audio_asset = next(item for item in audio_scan.json()["assets"] if item["isValid"])

    playlist = client.post(
        f"/api/v1/projects/{project_id}/playlists",
        json={"name": "Playlist Visual", "mode": "L1"},
    ).json()
    playlist_id = playlist["id"]
    added = client.post(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks",
        json={"assetId": audio_asset["id"]},
    )
    assert added.status_code == 201, added.text
    planned = client.post(
        f"/api/v1/projects/{project_id}/timeline/plan",
        json={"playlistId": playlist_id, "mode": "L1"},
    )
    assert planned.status_code == 200, planned.text

    saved = client.put(
        f"/api/v1/projects/{project_id}/visual-settings",
        json={
            "camera": "ken-burns",
            "cameraStrength": 1.2,
            "brightness": 0.05,
            "contrast": 1.1,
            "saturation": 1.2,
            "transition": "fade",
            "transitionDuration": 0.2,
            "loopVideos": True,
            "visualizer": visualizer,
            "visualizerColor": "#38bdf8",
            "visualizerPosition": "bottom",
            "visualizerOpacity": 0.8,
        },
    )
    assert saved.status_code == 200, saved.text

    job_response = client.post(
        f"/api/v1/projects/{project_id}/render-jobs",
        json={"name": f"Render {visualizer}", "mode": "L1", "settings": {"width": 320, "height": 240}},
    )
    assert job_response.status_code == 201, job_response.text
    job_id = job_response.json()["id"]

    detail = None
    status = None
    for _ in range(150):
        detail = client.get(f"/api/v1/projects/{project_id}/render-jobs/{job_id}")
        assert detail.status_code == 200, detail.text
        status = detail.json()["status"]
        if status in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.2)

    assert status == "completed", detail.text if detail else ""
    output_path = Path(detail.json()["outputPath"])
    assert output_path.is_file()
    assert output_path.stat().st_size > 0
