"""FFmpeg helpers shared by the audio engine."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import imageio_ffmpeg


class AudioEngineError(Exception):
    """Base error for audio engine failures."""


class FFmpegNotFoundError(AudioEngineError):
    """Raised when no usable FFmpeg binary can be found."""


def resolve_ffmpeg(override: str | None = None) -> str:
    """Return an FFmpeg executable path.

    ``override`` may be a full path or a command name found on ``PATH``. When
    it is empty, the static binary shipped by ``imageio-ffmpeg`` is used.
    """

    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(override)
        if found:
            return found
        raise FFmpegNotFoundError(f"FFmpeg tidak ditemukan: {override}")

    try:
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # pragma: no cover - depends on environment
        raise FFmpegNotFoundError("FFmpeg tidak tersedia.") from exc


def run_ffmpeg(
    args: list[str],
    *,
    ffmpeg: str | None = None,
    input_data: bytes | None = None,
    timeout: int = 300,
) -> subprocess.CompletedProcess[bytes]:
    """Run FFmpeg and return the completed process."""

    exe = resolve_ffmpeg(ffmpeg)
    command = [exe, "-hide_banner", "-loglevel", "error", *args]
    try:
        return subprocess.run(
            command,
            input=input_data,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioEngineError(f"FFmpeg gagal dijalankan: {exc}") from exc


def ffmpeg_text_output(args: list[str], *, ffmpeg: str | None = None) -> str:
    """Run FFmpeg and return combined stdout/stderr text."""

    result = run_ffmpeg(args, ffmpeg=ffmpeg)
    text = (result.stderr or b"").decode("utf-8", errors="replace")
    if result.stdout:
        text = text + "\n" + result.stdout.decode("utf-8", errors="replace")
    if result.returncode != 0 and not text.strip():
        raise AudioEngineError("FFmpeg gagal tanpa pesan kesalahan.")
    return text