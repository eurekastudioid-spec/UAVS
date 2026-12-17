"""Waveform generation using FFmpeg PCM decoding."""

from __future__ import annotations

import array
import sys
from dataclasses import asdict, dataclass

from .ffmpeg import AudioEngineError, resolve_ffmpeg, run_ffmpeg
from .probe import AudioProbeError, probe_audio


@dataclass(frozen=True)
class WaveformResult:
    peaks: list[float]
    sample_rate: int
    duration_seconds: float | None
    points: int

    def to_dict(self) -> dict:
        return asdict(self)


def generate_waveform(
    path: str,
    *,
    points: int = 200,
    sample_rate: int = 8000,
    ffmpeg: str | None = None,
) -> WaveformResult:
    """Decode audio to mono PCM and return normalized peak buckets."""

    if points < 1 or points > 4096:
        raise AudioEngineError("Jumlah titik waveform harus antara 1 dan 4096.")
    if sample_rate < 1000:
        raise AudioEngineError("Sample rate waveform terlalu rendah.")

    metadata = probe_audio(path, ffmpeg=ffmpeg)
    exe = resolve_ffmpeg(ffmpeg)
    result = run_ffmpeg(
        [
            "-i",
            str(path),
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-",
        ],
        ffmpeg=exe,
    )
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise AudioEngineError(message or "Gagal membuat waveform.")

    raw = result.stdout
    if len(raw) < 2:
        raise AudioProbeError(f"Audio tidak memiliki sampel yang dapat dibaca: {path}")

    samples = array.array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        raise AudioProbeError(f"Audio tidak memiliki sampel yang dapat dibaca: {path}")

    bucket_size = max(1, len(samples) // points)
    peaks: list[float] = []
    for index in range(points):
        start = index * bucket_size
        end = min(start + bucket_size, len(samples))
        if start >= len(samples):
            break
        chunk = samples[start:end]
        peak = max((abs(value) for value in chunk), default=0) / 32768.0
        peaks.append(peak)

    if not peaks:
        raise AudioProbeError(f"Audio tidak memiliki sampel yang dapat dibaca: {path}")

    max_peak = max(peaks) or 1.0
    peaks = [round(value / max_peak, 6) for value in peaks]

    return WaveformResult(
        peaks=peaks,
        sample_rate=sample_rate,
        duration_seconds=metadata.duration_seconds,
        points=len(peaks),
    )


