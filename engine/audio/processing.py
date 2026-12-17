"""Audio processing operations."""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

from .ffmpeg import AudioEngineError, resolve_ffmpeg, run_ffmpeg
from .loudness import analyze_loudness
from .probe import probe_audio


def _codec_args(output: Path) -> list[str]:
    suffix = output.suffix.lower()
    if suffix == ".mp3":
        return ["-c:a", "libmp3lame"]
    if suffix in {".m4a", ".aac"}:
        return ["-c:a", "aac"]
    if suffix == ".flac":
        return ["-c:a", "flac"]
    if suffix == ".ogg":
        return ["-c:a", "libvorbis"]
    return ["-c:a", "pcm_s16le"]


def normalize_audio(
    input_path: str,
    output_path: str,
    *,
    target_lufs: float = -16.0,
    true_peak: float = -1.5,
    lra: float = 11.0,
    two_pass: bool = True,
    ffmpeg: str | None = None,
) -> dict:
    """Normalize audio to a target loudness using EBU R128."""

    metadata = probe_audio(input_path, ffmpeg=ffmpeg)
    source = Path(input_path)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    measured: dict[str, str] = {}
    if two_pass:
        exe = resolve_ffmpeg(ffmpeg)
        result = run_ffmpeg(
            [
                "-loglevel",
                "info",
                "-i",
                str(source),
                "-af",
                f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}:print_format=json",
                "-f",
                "null",
                "-",
            ],
            ffmpeg=exe,
        )
        text = (result.stderr or b"").decode("utf-8", errors="replace")
        json_match = re.search(r"\{\s*\"input_i\".*?\}", text, re.DOTALL)
        if json_match:
            try:
                measured = json.loads(json_match.group(0))
            except json.JSONDecodeError:
                measured = {}

    if measured:
        af = (
            f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}:"
            f"measured_I={measured.get('input_i', target_lufs)}:"
            f"measured_TP={measured.get('input_tp', true_peak)}:"
            f"measured_LRA={measured.get('input_lra', lra)}:"
            f"measured_thresh={measured.get('input_thresh', -70)}:"
            f"offset={measured.get('target_offset', 0)}:"
            "linear=true"
        )
    else:
        af = f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}"

    exe = resolve_ffmpeg(ffmpeg)
    result = run_ffmpeg(
        ["-y", "-i", str(source), "-af", af, *_codec_args(destination), str(destination)],
        ffmpeg=exe,
    )
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise AudioEngineError(message or "Gagal menormalisasi audio.")

    output_metadata = probe_audio(str(destination), ffmpeg=ffmpeg)
    loudness = analyze_loudness(str(destination), ffmpeg=ffmpeg)
    return {
        "input": metadata.to_dict(),
        "outputPath": str(destination.resolve()),
        "targetLufs": target_lufs,
        "truePeak": true_peak,
        "lra": lra,
        "twoPass": two_pass,
        "measured": measured,
        "output": output_metadata.to_dict(),
        "loudness": loudness.to_dict(),
    }


def fade_audio(
    input_path: str,
    output_path: str,
    *,
    fade_in: float = 0.0,
    fade_out: float = 0.0,
    ffmpeg: str | None = None,
) -> dict:
    """Apply fade-in and/or fade-out to an audio file."""

    metadata = probe_audio(input_path, ffmpeg=ffmpeg)
    source = Path(input_path)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    duration = metadata.duration_seconds or 0.0
    filters: list[str] = []
    if fade_in and fade_in > 0:
        filters.append(f"afade=t=in:st=0:d={fade_in}")
    if fade_out and fade_out > 0 and duration > fade_out:
        filters.append(f"afade=t=out:st={duration - fade_out}:d={fade_out}")
    af = ",".join(filters) if filters else "anull"

    exe = resolve_ffmpeg(ffmpeg)
    result = run_ffmpeg(
        ["-y", "-i", str(source), "-af", af, *_codec_args(destination), str(destination)],
        ffmpeg=exe,
    )
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise AudioEngineError(message or "Gagal menerapkan fade.")

    return {
        "inputPath": str(source.resolve()),
        "outputPath": str(destination.resolve()),
        "fadeInSeconds": fade_in,
        "fadeOutSeconds": fade_out,
        "durationSeconds": duration,
    }


def crossfade_audio(
    input_paths: list[str],
    output_path: str,
    *,
    duration: float = 1.0,
    ffmpeg: str | None = None,
) -> dict:
    """Crossfade two or more audio files sequentially."""

    if len(input_paths) < 2:
        raise AudioEngineError("Crossfade membutuhkan minimal dua file audio.")
    if duration <= 0:
        raise AudioEngineError("Durasi crossfade harus lebih besar dari 0.")

    current = Path(input_paths[0]).expanduser()
    if not current.is_file():
        raise AudioEngineError(f"File audio tidak ditemukan: {current}")

    exe = resolve_ffmpeg(ffmpeg)
    temp_files: list[Path] = []
    try:
        for next_path in input_paths[1:]:
            nxt = Path(next_path).expanduser()
            if not nxt.is_file():
                raise AudioEngineError(f"File audio tidak ditemukan: {nxt}")
            with tempfile.NamedTemporaryFile(
                suffix=".wav", delete=False, dir=str(Path(output_path).parent or ".")
            ) as handle:
                temp_path = Path(handle.name)
            temp_files.append(temp_path)
            result = run_ffmpeg(
                [
                    "-y",
                    "-i",
                    str(current),
                    "-i",
                    str(nxt),
                    "-filter_complex",
                    f"acrossfade=d={duration}:c1=tri:c2=tri",
                    "-c:a",
                    "pcm_s16le",
                    str(temp_path),
                ],
                ffmpeg=exe,
            )
            if result.returncode != 0:
                message = result.stderr.decode("utf-8", errors="replace").strip()
                raise AudioEngineError(message or "Gagal melakukan crossfade.")
            current = temp_path

        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Move/re-encode to the requested output format.
        result = run_ffmpeg(
            ["-y", "-i", str(current), *_codec_args(destination), str(destination)],
            ffmpeg=exe,
        )
        if result.returncode != 0:
            message = result.stderr.decode("utf-8", errors="replace").strip()
            raise AudioEngineError(message or "Gagal menyimpan hasil crossfade.")
    finally:
        for temp_path in temp_files:
            temp_path.unlink(missing_ok=True)

    return {
        "inputPaths": [str(Path(p).resolve()) for p in input_paths],
        "outputPath": str(Path(output_path).resolve()),
        "crossfadeSeconds": duration,
        "fileCount": len(input_paths),
    }


def mix_audio(
    input_paths: list[str],
    output_path: str,
    *,
    ffmpeg: str | None = None,
) -> dict:
    """Mix multiple audio files into one file."""

    if len(input_paths) < 2:
        raise AudioEngineError("Mixing membutuhkan minimal dua file audio.")

    sources = [Path(p).expanduser() for p in input_paths]
    for source in sources:
        if not source.is_file():
            raise AudioEngineError(f"File audio tidak ditemukan: {source}")

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    args: list[str] = []
    for source in sources:
        args.extend(["-i", str(source)])
    filter_complex = f"amix=inputs={len(sources)}:duration=longest:dropout_transition=2[out]"
    exe = resolve_ffmpeg(ffmpeg)
    result = run_ffmpeg(
        [
            "-y",
            *args,
            "-filter_complex",
            filter_complex,
            "-map",
            "[out]",
            *_codec_args(destination),
            str(destination),
        ],
        ffmpeg=exe,
    )
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise AudioEngineError(message or "Gagal melakukan mixing audio.")

    return {
        "inputPaths": [str(source.resolve()) for source in sources],
        "outputPath": str(destination.resolve()),
        "inputCount": len(sources),
    }