"""EBU R128 loudness analysis."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .ffmpeg import AudioEngineError, ffmpeg_text_output, resolve_ffmpeg
from .probe import probe_audio


@dataclass(frozen=True)
class LoudnessResult:
    integrated_lufs: float | None
    loudness_range_lu: float | None
    true_peak_dbfs: float | None
    threshold_lufs: float | None

    def to_dict(self) -> dict:
        return asdict(self)


def analyze_loudness(path: str, *, ffmpeg: str | None = None) -> LoudnessResult:
    """Measure integrated loudness, LRA, and true peak with EBU R128."""

    probe_audio(path, ffmpeg=ffmpeg)
    exe = resolve_ffmpeg(ffmpeg)
    output = ffmpeg_text_output(
        ["-loglevel", "info", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        ffmpeg=exe,
    )

    integrated = _last_float(output, r"I:\s+(-?\d+(?:\.\d+)?)\s*LUFS")
    # LRA appears both as "LRA: 0.0 LU" in frames and in the summary.
    lra = _last_float(output, r"LRA:\s+(\d+(?:\.\d+)?)\s*LU")
    true_peak = _last_float(output, r"Peak:\s+(-?\d+(?:\.\d+)?)\s*dBFS")
    threshold = _last_float(output, r"Threshold:\s+(-?\d+(?:\.\d+)?)\s*LUFS")

    if integrated is None and true_peak is None:
        raise AudioEngineError("Gagal membaca hasil EBU R128 dari FFmpeg.")

    return LoudnessResult(
        integrated_lufs=integrated,
        loudness_range_lu=lra,
        true_peak_dbfs=true_peak,
        threshold_lufs=threshold,
    )


def _last_float(text: str, pattern: str) -> float | None:
    matches = re.findall(pattern, text)
    if not matches:
        return None
    try:
        return float(matches[-1])
    except ValueError:
        return None