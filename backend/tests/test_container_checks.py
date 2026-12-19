"""Checks that mirror the backend container build and the hybrid FFprobe lookup."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from backend.tests.test_devices_api import _fake_ffprobe, _render_command
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.services import render as render_service

DOCKERFILE = Path(__file__).resolve().parents[2] / "infrastructure" / "backend.Dockerfile"
# Same default PATH as a python:3.12-slim container, with no project env vars.
CLEAN_CONTAINER_ENV = {
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "HOME": "/tmp",
}


def _dockerfile_instructions() -> list[str]:
    """Join line continuations and return Dockerfile instructions."""
    instructions: list[str] = []
    current = ""
    for raw_line in DOCKERFILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not current and (not line or line.startswith("#")):
            continue
        if line.endswith("\\"):
            current += line[:-1] + " "
            continue
        current += line
        instructions.append(current)
        current = ""
    if current:
        instructions.append(current)
    return instructions


def test_dockerfile_installs_ffmpeg_and_runs_build_checks() -> None:
    instructions = _dockerfile_instructions()
    run_steps = [item for item in instructions if item.startswith("RUN ")]
    install = [step for step in run_steps if "apt-get install" in step and "ffmpeg" in step]
    assert install, "backend.Dockerfile must install the Debian ffmpeg package"
    joined = "\n".join(install)
    assert "/var/lib/apt/lists" in joined
    # The build check must run after install in the same layer.
    for binary in ("ffmpeg", "ffprobe"):
        assert f"{binary} -version" in joined


@pytest.mark.parametrize("binary", ["ffmpeg", "ffprobe"])
def test_docker_build_binary_check_runs_in_clean_environment(
    binary: str, tmp_path: Path
) -> None:
    """Run the Dockerfile version check in a clean env, like the image build does."""
    if os.name != "posix":
        pytest.skip("Clean container PATH check is POSIX only")
    if shutil.which(binary, path=CLEAN_CONTAINER_ENV["PATH"]) is None:
        pytest.skip(
            f"{binary} is not installed here; run this test in the Docker build image "
            "or on a host with ffmpeg/ffprobe on PATH"
        )
    result = subprocess.run(
        [binary, "-version"],
        env=CLEAN_CONTAINER_ENV,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip()


def _write_ffprobe(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    return _fake_ffprobe(directory)


def test_resolve_ffprobe_prefers_explicit_override(
    test_settings: Settings, tmp_path: Path
) -> None:
    bin_dir = tmp_path / "path-bin"
    _write_ffprobe(bin_dir)
    sibling_dir = tmp_path / "ffmpeg-bin"
    _write_ffprobe(sibling_dir)
    (sibling_dir / "ffmpeg").write_text("", encoding="utf-8")
    override = _write_ffprobe(tmp_path / "override")
    test_settings.ffprobe_path = str(override)
    test_settings.ffmpeg_path = str(sibling_dir / "ffmpeg")
    assert render_service.resolve_ffprobe(test_settings) == str(override)

    test_settings.ffprobe_path = str(tmp_path / "missing-ffprobe")
    with pytest.raises(render_service.FFprobeNotFoundError):
        render_service.resolve_ffprobe(test_settings)


def test_resolve_ffprobe_uses_sibling_of_ffmpeg_path(
    test_settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path_bin = tmp_path / "path-bin"
    _write_ffprobe(path_bin)
    monkeypatch.setenv("PATH", str(path_bin))
    sibling_dir = tmp_path / "ffmpeg-bin"
    sibling_probe = _write_ffprobe(sibling_dir)
    (sibling_dir / "ffmpeg").write_text("", encoding="utf-8")

    test_settings.ffprobe_path = None
    test_settings.ffmpeg_path = str(sibling_dir / "ffmpeg")
    assert render_service.resolve_ffprobe(test_settings) == str(sibling_probe)


def test_resolve_ffprobe_uses_path_fallback_like_docker(
    test_settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Docker sets no FFMPEG_PATH or FFPROBE_PATH, so lookup must use PATH."""
    if os.name != "posix":
        pytest.skip("Fake ffprobe script is POSIX only")
    bin_dir = tmp_path / "container-bin"
    probe = _write_ffprobe(bin_dir)
    monkeypatch.setenv("PATH", str(bin_dir))
    test_settings.ffprobe_path = None
    test_settings.ffmpeg_path = None
    assert render_service.resolve_ffprobe(test_settings) == str(probe)


def test_resolve_ffprobe_reports_missing_when_nothing_found(
    test_settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "empty-bin"))
    test_settings.ffprobe_path = None
    test_settings.ffmpeg_path = None
    with pytest.raises(render_service.FFprobeNotFoundError):
        render_service.resolve_ffprobe(test_settings)


def test_hybrid_upload_validates_with_path_ffprobe_like_docker(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Hybrid output validation must work with only ffprobe on PATH."""
    if os.name != "posix":
        pytest.skip("Fake ffprobe script is POSIX only")
    bin_dir = tmp_path / "container-bin"
    _write_ffprobe(bin_dir)
    monkeypatch.setenv("PATH", str(bin_dir))
    test_settings.ffprobe_path = None
    test_settings.ffmpeg_path = None
    device_id, token, project_id, job_id, command_id = _render_command(client, db_session)

    uploaded = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/output",
        headers={"X-Device-Token": token, "Content-Type": "application/octet-stream"},
        content=b"VALID-VIDEO-BYTES",
    )
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["duration"] == 1.5
    target = test_settings.render_output_dir / project_id / job_id / f"{job_id}.mp4"
    assert target.read_bytes() == b"VALID-VIDEO-BYTES"


def test_hybrid_upload_validates_with_sibling_ffprobe(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When FFMPEG_PATH is set without FFPROBE_PATH, ffprobe next to it is used."""
    if os.name != "posix":
        pytest.skip("Fake ffprobe script is POSIX only")
    monkeypatch.setenv("PATH", str(tmp_path / "empty-bin"))
    sibling_dir = tmp_path / "ffmpeg-bin"
    _write_ffprobe(sibling_dir)
    (sibling_dir / "ffmpeg").write_text("", encoding="utf-8")
    test_settings.ffprobe_path = None
    test_settings.ffmpeg_path = str(sibling_dir / "ffmpeg")
    device_id, token, project_id, job_id, command_id = _render_command(client, db_session)

    uploaded = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/output",
        headers={"X-Device-Token": token, "Content-Type": "application/octet-stream"},
        content=b"VALID-VIDEO-BYTES",
    )
    assert uploaded.status_code == 200, uploaded.text
    target = test_settings.render_output_dir / project_id / job_id / f"{job_id}.mp4"
    assert target.read_bytes() == b"VALID-VIDEO-BYTES"

