"""Audio probing (duration, sample rate, channels, codec, bitrate)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .ffmpeg import AudioEngineError, ffmpeg_text_output, resolve_ffmpeg


class AudioProbeError(AudioEngineError):
    """Raised when a file cannot be read as audio."""


@dataclass(frozen=True)
class AudioMetadata:
    path: str
    filename: str
    duration_seconds: float | None
    sample_rate: int | None
    channels: int | None
    codec: str | None
    bitrate_kbps: float | None
    container: str | None
    size_bytes: int
    sha256: str

    def to_dict(self) -> dict:
        return asdict(self)


_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_AUDIO_STREAM_RE = re.compile(
    r"Audio:\s*([^,\n]+?)(?:\s*\([^)]*\))?,\s*(\d+)\s*Hz,\s*([^,\n]+)"
)
_BITRATE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*kb/s")
_CONTAINER_RE = re.compile(r"Input #0,\s*([^,]+),\s*from")


def _parse_duration(text: str) -> float | None:
    match = _DURATION_RE.search(text)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _parse_channels(value: str) -> int | None:
    lowered = value.strip().lower()
    if "mono" in lowered:
        return 1
    if "stereo" in lowered:
        return 2
    match = re.search(r"(\d+)\s*channels?", lowered)
    if match:
        return int(match.group(1))
    # Common surround labels.
    if "5.1" in lowered:
        return 6
    if "7.1" in lowered:
        return 8
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_audio(path: str | Path, *, ffmpeg: str | None = None) -> AudioMetadata:
    """Probe an audio file and return real metadata."""

    source = Path(path).expanduser()
    if not source.is_file():
        raise AudioProbeError(f"File audio tidak ditemukan: {source}")
    if source.stat().st_size == 0:
        raise AudioProbeError(f"File audio kosong: {source}")

    exe = resolve_ffmpeg(ffmpeg)
    output = ffmpeg_text_output(["-loglevel", "info", "-i", str(source)], ffmpeg=exe)

    duration = _parse_duration(output)
    stream_match = _AUDIO_STREAM_RE.search(output)
    if not stream_match:
        raise AudioProbeError(f"File bukan audio yang didukung: {source}")

    codec = stream_match.group(1).strip()
    sample_rate = int(stream_match.group(2))
    channels = _parse_channels(stream_match.group(3))

    bitrate_match = _BITRATE_RE.search(output)
    bitrate = float(bitrate_match.group(1)) if bitrate_match else None

    container_match = _CONTAINER_RE.search(output)
    container = container_match.group(1).strip() if container_match else None

    return AudioMetadata(
        path=str(source.resolve()),
        filename=source.name,
        duration_seconds=duration,
        sample_rate=sample_rate,
        channels=channels,
        codec=codec,
        bitrate_kbps=bitrate,
        container=container,
        size_bytes=source.stat().st_size,
        sha256=_sha256(source),
    )