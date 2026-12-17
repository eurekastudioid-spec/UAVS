"""Tests for engine.audio (PHASE 2)."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest
from engine.audio import (
    AudioProbeError,
    analyze_loudness,
    crossfade_audio,
    fade_audio,
    generate_waveform,
    mix_audio,
    normalize_audio,
    probe_audio,
)


def make_wav(path: Path, *, duration: float = 1.0, sample_rate: int = 44100, frequency: float = 440.0) -> Path:
    frames = int(sample_rate * duration)
    with wave.open(str(path), "w") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        for index in range(frames):
            value = int(32767 * 0.4 * math.sin(2 * math.pi * frequency * index / sample_rate))
            wav.writeframes(struct.pack("<h", value))
    return path


def test_probe_audio_reads_real_metadata(tmp_path: Path):
    source = make_wav(tmp_path / "tone.wav", duration=1.0, sample_rate=44100)
    metadata = probe_audio(str(source))

    assert metadata.duration_seconds == pytest.approx(1.0, abs=0.05)
    assert metadata.sample_rate == 44100
    assert metadata.channels == 1
    assert metadata.codec is not None and "pcm" in metadata.codec.lower()
    assert metadata.sha256
    assert metadata.size_bytes > 0


def test_probe_audio_rejects_missing_file(tmp_path: Path):
    with pytest.raises(AudioProbeError):
        probe_audio(str(tmp_path / "missing.wav"))


def test_generate_waveform_returns_peaks(tmp_path: Path):
    source = make_wav(tmp_path / "tone.wav")
    waveform = generate_waveform(str(source), points=64)

    assert waveform.points == 64
    assert len(waveform.peaks) == 64
    assert all(0.0 <= peak <= 1.0 for peak in waveform.peaks)
    assert max(waveform.peaks) == 1.0


def test_analyze_loudness_returns_values(tmp_path: Path):
    source = make_wav(tmp_path / "tone.wav")
    loudness = analyze_loudness(str(source))

    assert loudness.integrated_lufs is not None
    assert loudness.true_peak_dbfs is not None
    assert loudness.loudness_range_lu is not None


def test_normalize_audio_and_cache(tmp_path: Path):
    source = make_wav(tmp_path / "tone.wav")
    output = tmp_path / "normalized.wav"

    result = normalize_audio(
        str(source),
        str(output),
        target_lufs=-20.0,
        true_peak=-2.0,
        two_pass=True,
    )

    assert Path(result["outputPath"]).is_file()
    assert result["loudness"]["integrated_lufs"] is not None
    # Normalization should move the loudness towards the requested target.
    assert abs(result["loudness"]["integrated_lufs"] + 20.0) < 5.0


def test_fade_audio_creates_output(tmp_path: Path):
    source = make_wav(tmp_path / "tone.wav")
    output = tmp_path / "faded.wav"

    result = fade_audio(str(source), str(output), fade_in=0.1, fade_out=0.1)

    assert Path(result["outputPath"]).is_file()
    assert Path(result["outputPath"]).stat().st_size > 0


def test_crossfade_audio_creates_output(tmp_path: Path):
    first = make_wav(tmp_path / "first.wav", frequency=440.0)
    second = make_wav(tmp_path / "second.wav", frequency=660.0)
    output = tmp_path / "crossfaded.wav"

    result = crossfade_audio([str(first), str(second)], str(output), duration=0.2)

    assert Path(result["outputPath"]).is_file()
    assert result["fileCount"] == 2


def test_mix_audio_creates_output(tmp_path: Path):
    first = make_wav(tmp_path / "first.wav", frequency=440.0)
    second = make_wav(tmp_path / "second.wav", frequency=660.0)
    output = tmp_path / "mixed.wav"

    result = mix_audio([str(first), str(second)], str(output))

    assert Path(result["outputPath"]).is_file()
    assert result["inputCount"] == 2

