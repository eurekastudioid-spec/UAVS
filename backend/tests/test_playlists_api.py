from pathlib import Path

from backend.tests.test_audio_api import make_wav
from PIL import Image


def test_playlist_and_timeline_plan(client, tmp_path: Path):
    audio_folder = tmp_path / "audio"
    audio_folder.mkdir()
    make_wav(audio_folder / "tone.wav")

    visual_folder = tmp_path / "visual"
    visual_folder.mkdir()
    Image.new("RGB", (8, 8)).save(visual_folder / "cover.png")

    project = client.post("/api/v1/projects", json={"name": "Playlist Test"}).json()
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

    track = client.post(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks",
        json={"assetId": audio_asset_id, "pinned": True},
    )
    assert track.status_code == 201

    planned = client.post(
        f"/api/v1/projects/{project_id}/timeline/plan",
        json={"playlistId": playlist_id, "mode": "L1"},
    )
    assert planned.status_code == 200
    body = planned.json()
    assert len(body["tracks"]) == 2
    audio_track = next(track for track in body["tracks"] if track["kind"] == "audio")
    visual_track = next(track for track in body["tracks"] if track["kind"] == "visual")
    assert len(audio_track["clips"]) == 1
    assert len(visual_track["clips"]) == 1
    assert body["clipCount"] == 2

    fetched = client.get(f"/api/v1/projects/{project_id}/timeline")
    assert fetched.status_code == 200
    assert fetched.json()["totalDurationSeconds"] == body["totalDurationSeconds"]


def _setup_project_with_tracks(client, tmp_path: Path, names: list[str], *, target_duration: float | None = None, settings: dict | None = None):
    audio_folder = tmp_path / "audio"
    audio_folder.mkdir(exist_ok=True)
    for name in names:
        make_wav(audio_folder / name)

    project = client.post("/api/v1/projects", json={"name": "Timeline Test"}).json()
    project_id = project["id"]

    scan = client.post(
        f"/api/v1/projects/{project_id}/scan",
        json={"folder": str(audio_folder), "kind": "audio"},
    )
    assert scan.status_code == 200
    assets = {item["filename"]: item["id"] for item in scan.json()["assets"]}

    playlist_payload = {"name": "Main", "mode": "L1"}
    if target_duration is not None:
        playlist_payload["targetDurationSeconds"] = target_duration
    if settings is not None:
        playlist_payload["settings"] = settings
    playlist = client.post(f"/api/v1/projects/{project_id}/playlists", json=playlist_payload).json()
    playlist_id = playlist["id"]

    for name in names:
        added = client.post(
            f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks",
            json={"assetId": assets[name]},
        )
        assert added.status_code == 201

    return project_id, playlist_id, assets


def test_timeline_l2_l3_l4_plan(client, tmp_path: Path):
    project_id, playlist_id, assets = _setup_project_with_tracks(client, tmp_path, ["a.wav", "b.wav", "c.wav"])

    for mode in ("L2", "L3", "L4"):
        planned = client.post(
            f"/api/v1/projects/{project_id}/timeline/plan",
            json={"playlistId": playlist_id, "mode": mode},
        )
        assert planned.status_code == 200
        body = planned.json()
        audio_track = next(track for track in body["tracks"] if track["kind"] == "audio")
        assert len(audio_track["clips"]) == 3
        labels = [clip["label"] for clip in audio_track["clips"]]
        assert set(labels) == {"a.wav", "b.wav", "c.wav"}


def test_timeline_pin_top_three(client, tmp_path: Path):
    project_id, playlist_id, assets = _setup_project_with_tracks(client, tmp_path, ["a.wav", "b.wav", "c.wav", "d.wav", "e.wav"])

    tracks = client.get(f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks").json()["items"]
    # Pin c and d (positions 2 and 3) so they should move before a and b.
    for track in tracks:
        if track["filename"] in {"c.wav", "d.wav"}:
            updated = client.patch(
                f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks/{track['id']}",
                json={"pinned": True},
            )
            assert updated.status_code == 200

    client.patch(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}",
        json={"settings": {"pinTopThree": True}},
    )

    planned = client.post(
        f"/api/v1/projects/{project_id}/timeline/plan",
        json={"playlistId": playlist_id, "mode": "L1"},
    )
    assert planned.status_code == 200
    audio_track = next(track for track in planned.json()["tracks"] if track["kind"] == "audio")
    labels = [clip["label"] for clip in audio_track["clips"]]
    assert labels[:2] == ["c.wav", "d.wav"]


def test_timeline_duplicate_removal(client, tmp_path: Path):
    project_id, playlist_id, assets = _setup_project_with_tracks(client, tmp_path, ["a.wav"])

    # Add the same asset a second time.
    added = client.post(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks",
        json={"assetId": assets["a.wav"]},
    )
    assert added.status_code == 201

    planned = client.post(
        f"/api/v1/projects/{project_id}/timeline/plan",
        json={"playlistId": playlist_id, "mode": "L1"},
    )
    assert planned.status_code == 200
    audio_track = next(track for track in planned.json()["tracks"] if track["kind"] == "audio")
    assert len(audio_track["clips"]) == 1


def test_timeline_target_duration(client, tmp_path: Path):
    project_id, playlist_id, assets = _setup_project_with_tracks(
        client, tmp_path, ["a.wav", "b.wav", "c.wav"], target_duration=0.5
    )

    planned = client.post(
        f"/api/v1/projects/{project_id}/timeline/plan",
        json={"playlistId": playlist_id, "mode": "L1"},
    )
    assert planned.status_code == 200
    audio_track = next(track for track in planned.json()["tracks"] if track["kind"] == "audio")
    assert len(audio_track["clips"]) == 1


def test_move_playlist_track_up_and_down(client, tmp_path: Path):
    project_id, playlist_id, assets = _setup_project_with_tracks(client, tmp_path, ["a.wav", "b.wav", "c.wav"])

    def track_id_for(filename: str) -> str:
        tracks = client.get(f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks").json()["items"]
        return next(track["id"] for track in tracks if track["filename"] == filename)

    def labels() -> list[str]:
        tracks = client.get(f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks").json()["items"]
        return [track["filename"] for track in sorted(tracks, key=lambda item: item["position"])]

    # Move b from position 1 to position 0.
    moved_up = client.patch(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks/{track_id_for('b.wav')}",
        json={"position": 0},
    )
    assert moved_up.status_code == 200
    assert labels() == ["b.wav", "a.wav", "c.wav"]

    # Move a from position 1 to position 2.
    moved_down = client.patch(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks/{track_id_for('a.wav')}",
        json={"position": 2},
    )
    assert moved_down.status_code == 200
    assert labels() == ["b.wav", "c.wav", "a.wav"]

    # Move a from position 2 to position 0.
    aid = track_id_for('a.wav')
    moved_to_top = client.patch(
        f"/api/v1/projects/{project_id}/playlists/{playlist_id}/tracks/{aid}",
        json={"position": 0},
    )
    assert moved_to_top.status_code == 200
    assert labels() == ["a.wav", "b.wav", "c.wav"]
