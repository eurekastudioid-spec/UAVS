"""Tests for /api/v1/audio (PHASE 2)."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest


def make_wav(path: Path, *, duration: float = 1.0, sample_rate: int = 44100) -> Path:
    frames = int(sample_rate * duration)
    with wave.open(str(path), "w") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        for index in range(frames):
            value = int(32767 * 0.4 * math.sin(2 * math.pi * 440 * index / sample_rate))
            wav.writeframes(struct.pack("<h", value))
    return path


def test_audio_analyze_endpoint(client, tmp_path: Path):
    source = make_wav(tmp_path / "tone.wav")
    response = client.post("/api/v1/audio/analyze", json={"path": str(source), "includeWaveform": True})

    assert response.status_code == 200
    body = response.json()
    assert body["metadata"]["sampleRate"] == 44100
    assert body["metadata"]["durationSeconds"] == pytest.approx(1.0, abs=0.05)
    assert body["loudness"]["integratedLufs"] is not None
    assert body["waveform"]["points"] == 200


def test_audio_normalize_endpoint_caches_result(client, tmp_path: Path):
    source = make_wav(tmp_path / "tone.wav")
    first = client.post(
        "/api/v1/audio/normalize",
        json={"path": str(source), "targetLufs": -20.0, "useCache": True},
    )
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["cached"] is False
    assert Path(first_body["outputPath"]).is_file()

    second = client.post(
        "/api/v1/audio/normalize",
        json={"path": str(source), "targetLufs": -20.0, "useCache": True},
    )
    assert second.status_code == 200
    assert second.json()["cached"] is True
    assert second.json()["outputPath"] == first_body["outputPath"]

    cache = client.get("/api/v1/audio/cache")
    assert cache.status_code == 200
    assert cache.json()["total"] == 1


def test_audio_invalid_path_returns_400(client):
    response = client.post("/api/v1/audio/analyze", json={"path": "/tmp/does-not-exist.wav"})
    assert response.status_code == 400


def test_audio_cache_invalidate(client, tmp_path: Path):
    source = make_wav(tmp_path / "tone.wav")
    normalized = client.post("/api/v1/audio/normalize", json={"path": str(source), "useCache": True})
    assert normalized.status_code == 200

    cleared = client.request("DELETE", "/api/v1/audio/cache", json={"clearAll": True})
    assert cleared.status_code == 200
    assert cleared.json()["removed"] >= 1

    cache = client.get("/api/v1/audio/cache")
    assert cache.json()["total"] == 0

def test_project_audio_asset_analysis_and_normalization(client, tmp_path: Path):
    folder = tmp_path / "audio"
    folder.mkdir()
    make_wav(folder / "tone.wav")

    project = client.post("/api/v1/projects", json={"name": "Audio Asset Test"}).json()
    project_id = project["id"]

    scan = client.post(
        f"/api/v1/projects/{project_id}/scan",
        json={"folder": str(folder), "kind": "audio"},
    )
    assert scan.status_code == 200
    asset_id = scan.json()["assets"][0]["id"]

    analyzed = client.post(
        f"/api/v1/projects/{project_id}/audio/analyze",
        json={"assetId": asset_id, "includeWaveform": True},
    )
    assert analyzed.status_code == 200
    assert analyzed.json()["metadata"]["filename"] == "tone.wav"

    normalized = client.post(
        f"/api/v1/projects/{project_id}/audio/normalize",
        json={"assetId": asset_id, "targetLufs": -20.0, "useCache": True},
    )
    assert normalized.status_code == 200
    assert normalized.json()["cached"] is False

    assets = client.get(f"/api/v1/projects/{project_id}/assets").json()["items"]
    asset = next(item for item in assets if item["id"] == asset_id)
    assert "audioAnalysis" in asset["metadata"]
    assert "audioNormalization" in asset["metadata"]
