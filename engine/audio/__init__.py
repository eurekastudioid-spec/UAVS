"""Audio engine for PHASE 2.

The package wraps FFmpeg operations that are needed by the studio: probing,
waveform generation, EBU R128 analysis, normalization, fades, crossfades,
mixing, and a content-addressed cache.
"""


from .ffmpeg import resolve_ffmpeg
from .loudness import LoudnessResult, analyze_loudness
from .probe import AudioMetadata, AudioProbeError, probe_audio
from .processing import (
    crossfade_audio,
    fade_audio,
    mix_audio,
    normalize_audio,
)
from .waveform import WaveformResult, generate_waveform

__all__ = [
    "AudioMetadata",
    "AudioProbeError",
    "LoudnessResult",
    "WaveformResult",
    "analyze_loudness",
    "crossfade_audio",
    "fade_audio",
    "generate_waveform",
    "mix_audio",
    "normalize_audio",
    "probe_audio",
    "resolve_ffmpeg",
]