"""Lyrics & Karaoke API tests (PHASE 6)."""

from __future__ import annotations

from pathlib import Path

from backend.tests.test_audio_api import make_wav
from engine.lyrics import parse_lyrics


def test_parse_lrc_srt_txt() -> None:
    lrc = parse_lyrics("lrc", "[00:01.00]Satu\n[00:03.50]Dua\n")
    assert [(item.start_ms, item.end_ms, item.text) for item in lrc] == [
        (1000, 3500, "Satu"),
        (3500, 8500, "Dua"),
    ]

    srt = parse_lyrics(
        "srt",
        "1\n00:00:01,000 --> 00:00:02,500\nHalo\n\n2\n00:00:03,000 --> 00:00:04,000\nDunia\n",
    )
    assert [(item.start_ms, item.end_ms, item.text) for item in srt] == [
        (1000, 2500, "Halo"),
        (3000, 4000, "Dunia"),
    ]

    txt = parse_lyrics("txt", "Baris satu\n\nBaris dua\n")
    assert [(item.start_ms, item.end_ms, item.text) for item in txt] == [
        (0, 0, "Baris satu"),
        (0, 0, "Baris dua"),
    ]

    bom_lrc = parse_lyrics("lrc", "\ufeff[00:01.00]Satu\r\n[00:02.00]Dua\r\n")
    assert [(item.start_ms, item.end_ms, item.text) for item in bom_lrc] == [
        (1000, 2000, "Satu"),
        (2000, 7000, "Dua"),
    ]


def test_lyrics_crud_and_segment_editor(client) -> None:
    project = client.post("/api/v1/projects", json={"name": "Proyek Lirik"}).json()
    project_id = project["id"]

    blank_title = client.post(
        f"/api/v1/projects/{project_id}/lyrics",
        json={"title": "   ", "sourceType": "txt", "rawText": "Baris"},
    )
    assert blank_title.status_code == 422

    created = client.post(
        f"/api/v1/projects/{project_id}/lyrics",
        json={
            "title": "Lagu Uji",
            "sourceType": "lrc",
            "language": "id",
            "rawText": "[00:01.00]Baris satu\n[00:03.50]Baris dua\n",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    lyrics_id = body["id"]
    assert len(body["segments"]) == 2
    assert body["segments"][0]["startMs"] == 1000
    assert body["segments"][0]["endMs"] == 3500
    assert body["segments"][1]["text"] == "Baris dua"

    listed = client.get(f"/api/v1/projects/{project_id}/lyrics")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    bad_segments = client.put(
        f"/api/v1/projects/{project_id}/lyrics/{lyrics_id}/segments",
        json={"segments": [{"startMs": 2000, "endMs": 1000, "text": "Salah"}]},
    )
    assert bad_segments.status_code == 400

    blank_segment = client.put(
        f"/api/v1/projects/{project_id}/lyrics/{lyrics_id}/segments",
        json={"segments": [{"startMs": 0, "endMs": 1000, "text": "   "}]},
    )
    assert blank_segment.status_code == 422

    saved = client.put(
        f"/api/v1/projects/{project_id}/lyrics/{lyrics_id}/segments",
        json={
            "segments": [
                {"startMs": 2500, "endMs": 4000, "text": "Kedua"},
                {"startMs": 500, "endMs": 2000, "text": "Pertama"},
            ]
        },
    )
    assert saved.status_code == 200, saved.text
    segments = saved.json()["segments"]
    assert [item["text"] for item in segments] == ["Pertama", "Kedua"]
    assert [item["position"] for item in segments] == [0, 1]

    updated = client.patch(
        f"/api/v1/projects/{project_id}/lyrics/{lyrics_id}",
        json={"title": "Judul Baru", "language": "en"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Judul Baru"
    assert updated.json()["language"] == "en"

    deleted = client.delete(f"/api/v1/projects/{project_id}/lyrics/{lyrics_id}")
    assert deleted.status_code == 204
    missing = client.get(f"/api/v1/projects/{project_id}/lyrics/{lyrics_id}")
    assert missing.status_code == 404


def test_audio_asset_stream(client, tmp_path: Path) -> None:
    folder = tmp_path / "audio"
    folder.mkdir()
    make_wav(folder / "tone.wav")

    project = client.post("/api/v1/projects", json={"name": "Proyek Audio Stream"}).json()
    project_id = project["id"]
    scan = client.post(
        f"/api/v1/projects/{project_id}/scan",
        json={"folder": str(folder), "kind": "audio"},
    )
    assert scan.status_code == 200
    asset_id = scan.json()["assets"][0]["id"]

    response = client.get(f"/api/v1/projects/{project_id}/assets/{asset_id}/audio")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/")
    assert len(response.content) > 0
