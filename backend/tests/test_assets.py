"""Asset scanner and asset API tests using real generated media files."""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

import pytest
from engine.scanner import ScanError, ScanLimitExceeded, find_ffmpeg, scan_folder
from engine.scanner import media as scanner_media
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.main import app
from app.models import AuditLog, Organization


def _ffmpeg() -> str | None:
    return find_ffmpeg()


requires_ffmpeg = pytest.mark.skipif(_ffmpeg() is None, reason="FFmpeg tidak tersedia")


def _write_wav(path: Path, seconds: float = 1.0, rate: int = 22050) -> None:
    frames = int(rate * seconds)
    samples = (
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * index / rate))) for index in range(frames)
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
    Image.new("RGB", (800, 600), (30, 100, 200)).save(folder / "cover.png")
    Image.new("RGB", (400, 300), (200, 100, 30)).save(folder / "photo.jpg")
    _write_wav(folder / "tone.wav")
    (folder / "rusak.mp3").write_bytes(b"this is not an audio file")
    (folder / "catatan.txt").write_text("bukan media", encoding="utf-8")
    (folder / ".tersembunyi.jpg").write_bytes(b"hidden")

    ffmpeg = _ffmpeg()
    if ffmpeg is not None:
        subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=640x360:rate=30",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440",
                "-t",
                "2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                str(folder / "clip.mp4"),
            ],
            check=True,
        )
        subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=330",
                "-t",
                "2",
                str(folder / "song.mp3"),
            ],
            check=True,
        )
    # Nested folder must be scanned recursively.
    nested = folder / "sub"
    nested.mkdir()
    Image.new("RGB", (200, 100), (10, 200, 100)).save(nested / "nested.webp")
    return folder


@requires_ffmpeg
def test_scan_folder_extracts_real_metadata_and_thumbnails(media_folder: Path, tmp_path: Path) -> None:
    thumbs = tmp_path / "thumbs"
    result = scan_folder(media_folder, thumbs, namespace="unit")

    items = {item.filename: item for item in result.items}
    assert "catatan.txt" not in items
    assert ".tersembunyi.jpg" not in items
    # Audio files are counted as skipped when only visual assets are requested.
    visual_only = scan_folder(media_folder, thumbs, kinds=["visual"], namespace="unit")
    visual_names = {item.filename for item in visual_only.items}
    assert {"clip.mp4", "cover.png", "photo.jpg", "nested.webp"} <= visual_names
    assert "tone.wav" not in visual_names and "song.mp3" not in visual_names
    assert visual_only.skipped_files == 3
    assert result.skipped_files == 0

    clip = items["clip.mp4"]
    assert clip.kind == "visual"
    assert clip.relative_path == "visual/clip.mp4"
    assert clip.is_valid is True
    assert clip.validation_error is None
    assert clip.duration_seconds == pytest.approx(2.0, abs=0.15)
    assert clip.metadata["media_type"] == "video"
    assert clip.metadata["width"] == 640
    assert clip.metadata["height"] == 360
    assert clip.metadata["video_codec"] == "h264"
    assert clip.metadata["audio_codec"] == "aac"
    assert clip.metadata["fps"] == pytest.approx(30.0)
    assert clip.thumbnail_file is not None
    thumbnail_path = thumbs / clip.thumbnail_file
    assert thumbnail_path.is_file()
    with Image.open(thumbnail_path) as thumb:
        assert thumb.format == "JPEG"
        assert thumb.size == (320, 180)

    cover = items["cover.png"]
    assert cover.kind == "visual"
    assert cover.is_valid is True
    assert cover.duration_seconds is None
    assert cover.metadata["width"] == 800
    assert cover.metadata["height"] == 600
    assert cover.metadata["format"] == "PNG"
    assert cover.thumbnail_file is not None
    assert (thumbs / cover.thumbnail_file).is_file()

    nested = items["nested.webp"]
    assert nested.relative_path == "visual/sub/nested.webp"

    song = items["song.mp3"]
    assert song.kind == "audio"
    assert song.is_valid is True
    assert song.duration_seconds == pytest.approx(2.0, abs=0.2)
    assert song.metadata["audio_codec"] == "mp3"
    assert song.thumbnail_file is not None
    with Image.open(thumbs / song.thumbnail_file) as thumb:
        assert thumb.format == "JPEG"
        assert thumb.size == (320, 180)

    tone = items["tone.wav"]
    assert tone.kind == "audio"
    assert tone.is_valid is True
    assert tone.duration_seconds == pytest.approx(1.0, abs=0.05)
    assert tone.metadata["audio_codec"] == "pcm_s16le"
    assert tone.metadata["sample_rate_hz"] == 22050
    assert tone.metadata["channels"] == 1

    broken = items["rusak.mp3"]
    assert broken.kind == "audio"
    assert broken.is_valid is False
    assert broken.thumbnail_file is None
    assert broken.validation_error and "FFmpeg" in broken.validation_error


def test_scan_errors_for_invalid_requests(media_folder: Path, tmp_path: Path) -> None:
    with pytest.raises(ScanError, match="tidak ditemukan"):
        scan_folder(tmp_path / "tidak-ada", tmp_path / "thumbs")
    with pytest.raises(ScanError, match="bukan folder"):
        scan_folder(media_folder / "cover.png", tmp_path / "thumbs")
    with pytest.raises(ScanLimitExceeded, match="lebih dari 1"):
        scan_folder(media_folder, tmp_path / "thumbs", max_files=1)
    with pytest.raises(ScanError, match="Jenis aset"):
        scan_folder(media_folder, tmp_path / "thumbs", kinds=["dokumen"])


def test_missing_ffmpeg_marks_audio_and_video_invalid(media_folder: Path, tmp_path: Path) -> None:
    result = scan_folder(
        media_folder,
        tmp_path / "thumbs",
        kinds=["audio"],
        ffmpeg="/tidak/ada/ffmpeg",
    )
    tone = next(item for item in result.items if item.filename == "tone.wav")
    assert tone.is_valid is False
    assert "FFmpeg" in (tone.validation_error or "")
    assert tone.thumbnail_file is None
    # Images can still be validated with Pillow even without FFmpeg.
    images = scan_folder(media_folder, tmp_path / "thumbs", kinds=["visual"], ffmpeg="/tidak/ada/ffmpeg")
    cover = next(item for item in images.items if item.filename == "cover.png")
    assert cover.is_valid is True


@requires_ffmpeg
def test_scan_api_upsert_resync_thumbnail_and_isolation(
    client: TestClient, db_session: Session, media_folder: Path, tmp_path: Path
) -> None:
    project = client.post("/api/v1/projects", json={"name": "Proyek Scan"}).json()
    project_id = project["id"]

    visual_folder = tmp_path / "visual_only"
    visual_folder.mkdir()
    shutil.copy(media_folder / "cover.png", visual_folder / "cover.png")
    shutil.copy(media_folder / "clip.mp4", visual_folder / "clip.mp4")
    audio_folder = tmp_path / "audio_only"
    audio_folder.mkdir()
    shutil.copy(media_folder / "tone.wav", audio_folder / "tone.wav")
    shutil.copy(media_folder / "song.mp3", audio_folder / "song.mp3")

    scan_response = client.post(
        f"/api/v1/projects/{project_id}/scan", json={"folder": str(visual_folder), "kind": "visual"}
    )
    assert scan_response.status_code == 200, scan_response.text
    summary = scan_response.json()
    assert summary["kind"] == "visual"
    assert summary["scanned"] == 2
    assert summary["added"] == 2
    assert summary["updated"] == 0
    assert summary["removed"] == 0
    assert summary["invalid"] == 0
    assert summary["folder"] == str(visual_folder.resolve())
    assets = {asset["filename"]: asset for asset in summary["assets"]}
    assert set(assets) == {"cover.png", "clip.mp4"}
    clip = assets["clip.mp4"]
    assert clip["isValid"] is True
    assert clip["hasThumbnail"] is True
    assert clip["durationSeconds"] == pytest.approx(2.0, abs=0.15)
    assert clip["relativePath"] == "visual/clip.mp4"
    assert clip["metadata"]["width"] == 640
    assert "thumbnail_file" in clip["metadata"]

    thumb = client.get(f"/api/v1/projects/{project_id}/assets/{clip['id']}/thumbnail")
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"
    assert thumb.content[:2] == b"\xff\xd8"

    # Scanning audio must not delete the visual assets of the same project.
    audio_response = client.post(
        f"/api/v1/projects/{project_id}/scan", json={"folder": str(audio_folder), "kind": "audio"}
    )
    assert audio_response.status_code == 200, audio_response.text
    audio_summary = audio_response.json()
    assert audio_summary["scanned"] == 2
    assert audio_summary["added"] == 2
    assert audio_summary["removed"] == 0
    all_assets = {asset["filename"]: asset for asset in audio_summary["assets"]}
    assert set(all_assets) == {"cover.png", "clip.mp4", "tone.wav", "song.mp3"}
    assert all(all_assets[name]["kind"] == "audio" for name in ("tone.wav", "song.mp3"))
    assert all_assets["tone.wav"]["hasThumbnail"] is True

    listed = client.get(f"/api/v1/projects/{project_id}/assets").json()
    assert listed["total"] == 4
    detail = client.get(f"/api/v1/projects/{project_id}").json()
    assert detail["counts"] == {
        "audioAssetCount": 2,
        "visualAssetCount": 2,
        "invalidAssetCount": 0,
    }

    # Rescanning without changes updates rows and keeps versions of assets unique.
    rescan = client.post(
        f"/api/v1/projects/{project_id}/scan", json={"folder": str(visual_folder), "kind": "visual"}
    ).json()
    assert rescan["added"] == 0
    assert rescan["updated"] == 2
    assert rescan["removed"] == 0
    assert len(rescan["assets"]) == 4

    # Removing a file from the folder removes its asset row and thumbnail on the next scan.
    old_thumb_name = clip["metadata"]["thumbnail_file"]
    thumbnail_dir = tmp_path / "thumbnails"
    assert (thumbnail_dir / old_thumb_name).is_file()
    (visual_folder / "clip.mp4").unlink()
    after_remove = client.post(
        f"/api/v1/projects/{project_id}/scan", json={"folder": str(visual_folder), "kind": "visual"}
    ).json()
    assert after_remove["added"] == 0
    assert after_remove["updated"] == 1
    assert after_remove["removed"] == 1
    assert not (thumbnail_dir / old_thumb_name).exists()
    remaining = {asset["filename"] for asset in after_remove["assets"]}
    assert remaining == {"cover.png", "tone.wav", "song.mp3"}
    assert client.get(f"/api/v1/projects/{project_id}/assets/{clip['id']}/thumbnail").status_code == 404

    # Other organizations cannot list, scan, or read thumbnails of this project.
    other_org = Organization(name="Lain", slug="lain-scan", plan="pro")
    db_session.add(other_org)
    db_session.commit()
    headers = {"X-Organization-Id": other_org.id}
    cover_id = assets["cover.png"]["id"]
    assert client.get(f"/api/v1/projects/{project_id}/assets", headers=headers).status_code == 404
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/scan",
            json={"folder": str(visual_folder), "kind": "visual"},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/projects/{project_id}/assets/{cover_id}/thumbnail", headers=headers
        ).status_code
        == 404
    )

    actions = {log.action for log in db_session.scalars(select(AuditLog)).all()}
    assert "project.assets.scanned" in actions

    # Deleting the project removes its asset rows and thumbnail files on disk.
    remaining_thumbnails = [
        asset["metadata"]["thumbnail_file"]
        for asset in after_remove["assets"]
        if "thumbnail_file" in asset["metadata"]
    ]
    assert len(remaining_thumbnails) == 3
    assert all((thumbnail_dir / name).is_file() for name in remaining_thumbnails)
    assert client.delete(f"/api/v1/projects/{project_id}").status_code == 204
    assert not any((thumbnail_dir / name).exists() for name in remaining_thumbnails)
    assert client.get(f"/api/v1/projects/{project_id}/assets").status_code == 404


def test_scan_api_reports_invalid_files_and_missing_folder(
    client: TestClient, media_folder: Path
) -> None:
    project = client.post("/api/v1/projects", json={"name": "Proyek Rusak"}).json()
    project_id = project["id"]

    folder = media_folder / "campur"
    folder.mkdir()
    shutil.copy(media_folder / "cover.png", folder / "cover.png")
    shutil.copy(media_folder / "rusak.mp3", folder / "rusak.mp3")
    if _ffmpeg() is not None:
        shutil.copy(media_folder / "song.mp3", folder / "song.mp3")

    response = client.post(
        f"/api/v1/projects/{project_id}/scan", json={"folder": str(folder), "kind": "audio"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["invalid"] == 1
    assert {asset["filename"] for asset in body["assets"]} == {"rusak.mp3", "song.mp3"}
    broken = next(asset for asset in body["assets"] if asset["filename"] == "rusak.mp3")
    assert broken["isValid"] is False
    assert broken["validationError"]
    assert broken["hasThumbnail"] is False
    counts = client.get(f"/api/v1/projects/{project_id}").json()["counts"]
    assert counts["invalidAssetCount"] == 1
    assert counts["audioAssetCount"] == 2

    missing = client.post(
        f"/api/v1/projects/{project_id}/scan", json={"folder": "/folder/yang/tidak/ada", "kind": "audio"}
    )
    assert missing.status_code == 400
    assert "tidak ditemukan" in missing.json()["detail"]

    assert (
        client.post(f"/api/v1/projects/{project_id}/scan", json={"folder": " ", "kind": "audio"}).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/scan", json={"folder": str(folder), "kind": "dokumen"}
        ).status_code
        == 422
    )


def test_scan_reports_missing_ffmpeg_honestly(db_session: Session, media_folder: Path, tmp_path: Path) -> None:
    settings = Settings(thumbnail_dir=tmp_path / "thumbs", ffmpeg_path="/tidak/ada/ffmpeg")

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as test_client:
            project = test_client.post("/api/v1/projects", json={"name": "Tanpa FFmpeg"}).json()
            folder = tmp_path / "audio"
            folder.mkdir()
            shutil.copy(media_folder / "tone.wav", folder / "tone.wav")
            response = test_client.post(
                f"/api/v1/projects/{project['id']}/scan",
                json={"folder": str(folder), "kind": "audio"},
            )
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["invalid"] == 1
            asset = body["assets"][0]
            assert asset["isValid"] is False
            assert "FFmpeg tidak tersedia" in asset["validationError"]
            assert asset["hasThumbnail"] is False
    finally:
        app.dependency_overrides.clear()


def test_parse_ffmpeg_probe_handles_empty_output() -> None:
    result = scanner_media.parse_ffmpeg_probe("")
    assert result.duration_seconds is None
    assert result.video_codec is None
    assert result.audio_codec is None
