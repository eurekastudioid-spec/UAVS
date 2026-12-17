"""Timeline Editor API tests (PHASE 6)."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from backend.tests.test_audio_api import make_wav
from engine.scanner import find_ffmpeg
from PIL import Image

requires_ffmpeg = pytest.mark.skipif(find_ffmpeg() is None, reason="FFmpeg tidak tersedia")


def _setup_timeline(client, tmp_path: Path) -> tuple[str, str]:
    audio_folder = tmp_path / "audio"
    audio_folder.mkdir()
    make_wav(audio_folder / "tone.wav")
    visual_folder = tmp_path / "visual"
    visual_folder.mkdir()
    Image.new("RGB", (32, 32), (20, 80, 160)).save(visual_folder / "cover.png")

    project = client.post("/api/v1/projects", json={"name": "Proyek Timeline Editor"}).json()
    project_id = project["id"]
    audio_scan = client.post(
        f"/api/v1/projects/{project_id}/scan",
        json={"folder": str(audio_folder), "kind": "audio"},
    )
    assert audio_scan.status_code == 200
    audio_asset_id = audio_scan.json()["assets"][0]["id"]
    visual_scan = client.post(
        f"/api/v1/projects/{project_id}/scan",
        json={"folder": str(visual_folder), "kind": "visual"},
    )
    assert visual_scan.status_code == 200

    playlist = client.post(
        f"/api/v1/projects/{project_id}/playlists",
        json={"name": "Main", "mode": "L1"},
    ).json()
    playlist_id = playlist["id"]
    added = client.post(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks",
        json={"assetId": audio_asset_id},
    )
    assert added.status_code == 201
    planned = client.post(
        f"/api/v1/projects/{project_id}/timeline/plan",
        json={"playlistId": playlist_id, "mode": "L1"},
    )
    assert planned.status_code == 200, planned.text
    return project_id, playlist_id


def _track(body: dict, kind: str) -> dict:
    return next(track for track in body["tracks"] if track["kind"] == kind)


def test_timeline_clip_edit_split_delete_and_lock(client, tmp_path: Path) -> None:
    project_id, _ = _setup_timeline(client, tmp_path)
    timeline = client.get(f"/api/v1/projects/{project_id}/timeline").json()
    audio_track = _track(timeline, "audio")
    visual_track = _track(timeline, "visual")
    audio_clip = audio_track["clips"][0]
    visual_clip = visual_track["clips"][0]

    trimmed = client.patch(
        f"/api/v1/projects/{project_id}/timeline/clips/{audio_clip['id']}",
        json={"durationSeconds": 0.5, "inPointSeconds": 0.1},
    )
    assert trimmed.status_code == 200, trimmed.text
    updated_audio = _track(trimmed.json(), "audio")["clips"][0]
    assert updated_audio["durationSeconds"] == 0.5
    assert updated_audio["inPointSeconds"] == 0.1

    too_long = client.patch(
        f"/api/v1/projects/{project_id}/timeline/clips/{audio_clip['id']}",
        json={"durationSeconds": 5.0},
    )
    assert too_long.status_code == 400

    locked = client.patch(
        f"/api/v1/projects/{project_id}/timeline/tracks/{audio_track['id']}",
        json={"locked": True},
    )
    assert locked.status_code == 200
    assert _track(locked.json(), "audio")["locked"] is True

    blocked = client.patch(
        f"/api/v1/projects/{project_id}/timeline/clips/{audio_clip['id']}",
        json={"durationSeconds": 0.4},
    )
    assert blocked.status_code == 400

    unlocked = client.patch(
        f"/api/v1/projects/{project_id}/timeline/tracks/{audio_track['id']}",
        json={"locked": False, "name": "Audio Edit"},
    )
    assert unlocked.status_code == 200
    assert _track(unlocked.json(), "audio")["name"] == "Audio Edit"

    blank_name = client.patch(
        f"/api/v1/projects/{project_id}/timeline/tracks/{audio_track['id']}",
        json={"name": "   "},
    )
    assert blank_name.status_code == 422

    split = client.post(
        f"/api/v1/projects/{project_id}/timeline/clips/{audio_clip['id']}/split",
        json={"atSeconds": 0.3},
    )
    assert split.status_code == 200, split.text
    clips = _track(split.json(), "audio")["clips"]
    assert len(clips) == 2
    assert clips[0]["durationSeconds"] == 0.3
    assert clips[1]["startSeconds"] == 0.3
    assert clips[1]["durationSeconds"] == 0.2
    assert clips[1]["inPointSeconds"] == 0.4

    bad_split = client.post(
        f"/api/v1/projects/{project_id}/timeline/clips/{clips[0]['id']}/split",
        json={"atSeconds": 0.3},
    )
    assert bad_split.status_code == 400

    deleted = client.delete(
        f"/api/v1/projects/{project_id}/timeline/clips/{clips[1]['id']}"
    )
    assert deleted.status_code == 200, deleted.text
    remaining = _track(deleted.json(), "audio")["clips"]
    assert len(remaining) == 1
    assert remaining[0]["position"] == 0

    visual_updated = client.patch(
        f"/api/v1/projects/{project_id}/timeline/clips/{visual_clip['id']}",
        json={"startSeconds": 0.2},
    )
    assert visual_updated.status_code == 200
    assert _track(visual_updated.json(), "visual")["clips"][0]["startSeconds"] == 0.2


def _wait_for_render(client, project_id: str, job_id: str) -> dict:
    detail: dict = {}
    for _ in range(150):
        response = client.get(f"/api/v1/projects/{project_id}/render-jobs/{job_id}")
        assert response.status_code == 200, response.text
        detail = response.json()
        if detail["status"] in {"completed", "failed", "cancelled"}:
            return detail
        time.sleep(0.2)
    return detail


@requires_ffmpeg
def test_render_after_audio_split_and_gap(client, tmp_path: Path) -> None:
    project_id, _ = _setup_timeline(client, tmp_path)
    timeline = client.get(f"/api/v1/projects/{project_id}/timeline").json()
    audio_track = _track(timeline, "audio")
    first = audio_track["clips"][0]

    trimmed = client.patch(
        f"/api/v1/projects/{project_id}/timeline/clips/{first['id']}",
        json={"durationSeconds": 0.5, "inPointSeconds": 0.1},
    )
    assert trimmed.status_code == 200, trimmed.text

    split = client.post(
        f"/api/v1/projects/{project_id}/timeline/clips/{first['id']}/split",
        json={"atSeconds": 0.3},
    )
    assert split.status_code == 200, split.text
    clips = _track(split.json(), "audio")["clips"]
    assert len(clips) == 2
    second = clips[1]

    overlap = client.patch(
        f"/api/v1/projects/{project_id}/timeline/clips/{second['id']}",
        json={"startSeconds": 0.2},
    )
    assert overlap.status_code == 400

    moved = client.patch(
        f"/api/v1/projects/{project_id}/timeline/clips/{second['id']}",
        json={"startSeconds": 0.5},
    )
    assert moved.status_code == 200, moved.text
    assert _track(moved.json(), "audio")["clips"][1]["startSeconds"] == 0.5

    job = client.post(
        f"/api/v1/projects/{project_id}/render-jobs",
        json={"name": "Render Split", "mode": "L1"},
    )
    assert job.status_code == 201, job.text
    detail = _wait_for_render(client, project_id, job.json()["id"])
    assert detail.get("status") == "completed", detail
    assert Path(detail["outputPath"]).is_file()
