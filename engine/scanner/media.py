"""Media probing and thumbnail helpers for the asset scanner.

FFmpeg is located from ``FFMPEG_EXECUTABLE``/``FFMPEG_PATH`` first, then from the
``imageio-ffmpeg`` package. No media data is invented: when FFmpeg is missing,
audio and video files are reported as invalid with a clear message.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

THUMBNAIL_SIZE = (320, 180)
FFMPEG_TIMEOUT_SECONDS = 45

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_BITRATE_RE = re.compile(r"bitrate:\s*(\d+)\s*kb/s")
_VIDEO_STREAM_RE = re.compile(r"Stream #\S+.*?:\s*Video:\s*([A-Za-z0-9_]+)(.*)")
_AUDIO_STREAM_RE = re.compile(r"Stream #\S+.*?:\s*Audio:\s*([A-Za-z0-9_]+)(.*)")
_DIMENSIONS_RE = re.compile(r"(?<![0-9A-Za-z])(\d{2,5})x(\d{2,5})(?![0-9A-Za-z])")
_FPS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*fps")
_SAMPLE_RATE_RE = re.compile(r"(\d+)\s*Hz")
_CHANNELS_RE = re.compile(r"\b(mono|stereo)\b|(\d+)\s*channels")


@dataclass
class ProbeResult:
    duration_seconds: float | None = None
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    fps: float | None = None
    bitrate_kbps: int | None = None
    sample_rate_hz: int | None = None
    channels: int | None = None
    container: str | None = None
    errors: list[str] = field(default_factory=list)


def find_ffmpeg() -> str | None:
    """Return a usable FFmpeg executable path, or None when unavailable."""
    import os

    for variable in ("FFMPEG_EXECUTABLE", "FFMPEG_PATH"):
        candidate = os.environ.get(variable, "").strip()
        if candidate and Path(candidate).is_file():
            return candidate

    try:
        import imageio_ffmpeg

        executable = imageio_ffmpeg.get_ffmpeg_exe()
        if executable and Path(executable).is_file():
            return executable
    except (ImportError, RuntimeError, OSError):  # pragma: no cover - optional binary
        pass

    return shutil.which("ffmpeg")


def _parse_channel_count(channels_text: str | None) -> int | None:
    if not channels_text:
        return None
    lowered = channels_text.lower()
    if lowered == "mono":
        return 1
    if lowered == "stereo":
        return 2
    match = re.search(r"(\d+)\s*channels", lowered)
    return int(match.group(1)) if match else None


def parse_ffmpeg_probe(stderr: str) -> ProbeResult:
    """Parse the human-readable output of ``ffmpeg -i``."""
    result = ProbeResult()

    container_match = re.search(r"Input #0,\s*([^,]+),\s*from", stderr)
    if container_match:
        result.container = container_match.group(1).strip()

    duration_match = _DURATION_RE.search(stderr)
    if duration_match:
        hours, minutes, seconds = duration_match.groups()
        result.duration_seconds = round(int(hours) * 3600 + int(minutes) * 60 + float(seconds), 3)

    bitrate_match = _BITRATE_RE.search(stderr)
    if bitrate_match:
        result.bitrate_kbps = int(bitrate_match.group(1))

    video_match = _VIDEO_STREAM_RE.search(stderr)
    if video_match:
        codec, rest = video_match.group(1), video_match.group(2)
        result.video_codec = codec
        dimensions = _DIMENSIONS_RE.search(rest)
        if dimensions:
            result.width = int(dimensions.group(1))
            result.height = int(dimensions.group(2))
        fps_match = _FPS_RE.search(rest)
        if fps_match:
            result.fps = round(float(fps_match.group(1)), 3)

    audio_match = _AUDIO_STREAM_RE.search(stderr)
    if audio_match:
        codec, rest = audio_match.group(1), audio_match.group(2)
        result.audio_codec = codec
        rate_match = _SAMPLE_RATE_RE.search(rest)
        if rate_match:
            result.sample_rate_hz = int(rate_match.group(1))
        channels_match = _CHANNELS_RE.search(rest)
        if channels_match:
            result.channels = _parse_channel_count(channels_match.group(0))

    return result


def _run(command: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=FFMPEG_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def probe_with_ffmpeg(path: Path, ffmpeg: str) -> ProbeResult:
    """Read container and stream metadata through ``ffmpeg -i``."""
    if not Path(ffmpeg).is_file():
        return ProbeResult(
            errors=[
                "FFmpeg tidak tersedia. Pasang FFmpeg atau paket imageio-ffmpeg untuk memeriksa file ini."
            ]
        )
    completed = _run([ffmpeg, "-hide_banner", "-i", str(path)])
    if completed is None:
        return ProbeResult(errors=["FFmpeg gagal dijalankan atau melebihi batas waktu."])
    result = parse_ffmpeg_probe(completed.stderr)
    if result.duration_seconds is None and result.video_codec is None and result.audio_codec is None:
        result.errors.append("Struktur file media tidak dapat dibaca oleh FFmpeg.")
    return result


def probe_image(path: Path) -> tuple[dict[str, Any], str | None]:
    """Validate an image with Pillow and return its real metadata."""
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            width, height = image.size
            metadata: dict[str, Any] = {
                "width": width,
                "height": height,
                "format": image.format,
                "mode": image.mode,
            }
            return metadata, None
    except Exception as exc:  # noqa: BLE001 - Pillow raises several unrelated error types
        return {}, f"Gambar tidak dapat dibaca: {exc.__class__.__name__}."


def write_image_thumbnail(path: Path, destination: Path) -> None:
    """Create a JPEG thumbnail that fits inside 320x180 without upscaling."""
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image)
        if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, (8, 15, 30))
            background.paste(rgba, mask=rgba.split()[-1])
            image = background
        elif image.mode != "RGB":
            image = image.convert("RGB")
        image.thumbnail(THUMBNAIL_SIZE, Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", THUMBNAIL_SIZE, (8, 15, 30))
        offset = ((THUMBNAIL_SIZE[0] - image.width) // 2, (THUMBNAIL_SIZE[1] - image.height) // 2)
        canvas.paste(image, offset)
        destination.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(destination, format="JPEG", quality=82, optimize=True)


def _ffmpeg_thumbnail(ffmpeg: str, arguments: list[str], destination: Path) -> bool:
    destination.parent.mkdir(parents=True, exist_ok=True)
    completed = _run([ffmpeg, "-hide_banner", "-loglevel", "error", *arguments, "-y", str(destination)])
    return completed is not None and completed.returncode == 0 and destination.is_file()


def write_video_thumbnail(
    path: Path, destination: Path, ffmpeg: str, duration_seconds: float | None
) -> bool:
    """Extract one real frame from a video into a JPEG thumbnail."""
    seek = 0.0
    if duration_seconds and duration_seconds > 0:
        seek = min(1.0, max(0.0, duration_seconds * 0.1))
    return _ffmpeg_thumbnail(
        ffmpeg,
        [
            "-ss",
            f"{seek:.3f}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            (
                "scale=320:180:force_original_aspect_ratio=decrease,"
                "pad=320:180:(ow-iw)/2:(oh-ih)/2:color=0x080f1e"
            ),
            "-q:v",
            "4",
        ],
        destination,
    )


def write_audio_thumbnail(path: Path, destination: Path, ffmpeg: str) -> bool:
    """Render a real waveform preview from audio samples into a JPEG thumbnail."""
    return _ffmpeg_thumbnail(
        ffmpeg,
        [
            "-i",
            str(path),
            "-filter_complex",
            (
                "aformat=channel_layouts=mono,"
                "showwavespic=s=320x180:colors=38bdf8|f97316:scale=sqrt,"
                "format=yuvj420p"
            ),
            "-frames:v",
            "1",
            "-q:v",
            "4",
        ],
        destination,
    )
