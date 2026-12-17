"""Folder scanner: validates media files, extracts real metadata, builds thumbnails."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.scanner import media

AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg"})
VISUAL_IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp"})
VISUAL_VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".webm", ".avi"})
VISUAL_EXTENSIONS = VISUAL_IMAGE_EXTENSIONS | VISUAL_VIDEO_EXTENSIONS
SUPPORTED_KINDS = ("visual", "audio")

IGNORED_NAMES = frozenset({"thumbs.db", "desktop.ini", ".ds_store"})
DEFAULT_MAX_FILES = 2000


class ScanError(Exception):
    """Base error for invalid scan requests."""


class ScanLimitExceeded(ScanError):
    """Raised when a folder holds more candidate files than the configured limit."""


@dataclass
class ScanItem:
    kind: str
    filename: str
    relative_path: str
    size_bytes: int
    sha256: str
    duration_seconds: float | None
    metadata: dict[str, Any]
    is_valid: bool
    validation_error: str | None
    thumbnail_file: str | None = None


@dataclass
class FolderScanResult:
    folder: str
    kinds: list[str]
    items: list[ScanItem] = field(default_factory=list)
    skipped_files: int = 0


def classify_extension(suffix: str) -> str | None:
    lowered = suffix.lower()
    if lowered in AUDIO_EXTENSIONS:
        return "audio"
    if lowered in VISUAL_EXTENSIONS:
        return "visual"
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _thumbnail_name(namespace: str, relative_path: str) -> str:
    key = f"{namespace}:{relative_path}".encode()
    return f"{hashlib.sha1(key).hexdigest()}.jpg"


def _is_candidate(directory: Path, name: str, kinds: set[str]) -> tuple[Path, str] | None:
    if name.startswith(".") or name.lower() in IGNORED_NAMES:
        return None
    path = directory / name
    if path.is_symlink() or not path.is_file():
        return None
    kind = classify_extension(path.suffix)
    if kind is None or kind not in kinds:
        return None
    return path, kind


def _collect_candidates(folder: Path, kinds: set[str], max_files: int) -> tuple[list[tuple[Path, str]], int]:
    candidates: list[tuple[Path, str]] = []
    skipped = 0

    for current_dir, dirnames, filenames in os.walk(folder, followlinks=False):
        current_path = Path(current_dir)
        # Do not descend into hidden or symlinked directories.
        dirnames[:] = sorted(
            name for name in dirnames if not name.startswith(".") and not (current_path / name).is_symlink()
        )
        for name in sorted(filenames):
            candidate = _is_candidate(current_path, name, kinds)
            if candidate is None:
                if not name.startswith(".") and classify_extension(Path(name).suffix) is not None:
                    skipped += 1
                continue
            candidates.append(candidate)
            if len(candidates) > max_files:
                raise ScanLimitExceeded(
                    f"Folder berisi lebih dari {max_files} file media. Pecah folder atau naikkan batas scan."
                )

    return candidates, skipped


def _scan_item(
    path: Path,
    kind: str,
    relative_path: str,
    folder: Path,
    thumbnail_dir: Path,
    namespace: str,
    ffmpeg: str | None,
) -> ScanItem:
    size_bytes = path.stat().st_size
    sha256 = _sha256(path)
    metadata: dict[str, Any] = {"source_folder": str(folder)}
    thumbnail_file: str | None = None
    is_valid = True
    validation_error: str | None = None
    duration_seconds: float | None = None

    if size_bytes == 0:
        return ScanItem(
            kind=kind,
            filename=path.name,
            relative_path=relative_path,
            size_bytes=0,
            sha256=sha256,
            duration_seconds=None,
            metadata=metadata,
            is_valid=False,
            validation_error="File kosong (0 byte).",
        )

    suffix = path.suffix.lower()
    thumbnail_path = thumbnail_dir / _thumbnail_name(namespace, relative_path)

    if kind == "visual" and suffix in VISUAL_IMAGE_EXTENSIONS:
        image_metadata, error = media.probe_image(path)
        metadata.update(image_metadata)
        metadata["media_type"] = "image"
        if error:
            return ScanItem(
                kind=kind,
                filename=path.name,
                relative_path=relative_path,
                size_bytes=size_bytes,
                sha256=sha256,
                duration_seconds=None,
                metadata=metadata,
                is_valid=False,
                validation_error=error,
            )
        try:
            media.write_image_thumbnail(path, thumbnail_path)
            thumbnail_file = thumbnail_path.name
        except (OSError, ValueError) as exc:
            metadata["thumbnail_error"] = f"Thumbnail gagal dibuat: {exc.__class__.__name__}."
    else:
        metadata["media_type"] = "video" if kind == "visual" else "audio"
        if ffmpeg is None:
            is_valid = False
            validation_error = (
                "FFmpeg tidak tersedia. Pasang FFmpeg atau paket imageio-ffmpeg untuk memeriksa file ini."
            )
            metadata["thumbnail_error"] = validation_error
        else:
            probe = media.probe_with_ffmpeg(path, ffmpeg)
            duration_seconds = probe.duration_seconds
            metadata.update(
                {
                    key: value
                    for key, value in {
                        "width": probe.width,
                        "height": probe.height,
                        "video_codec": probe.video_codec,
                        "audio_codec": probe.audio_codec,
                        "fps": probe.fps,
                        "bitrate_kbps": probe.bitrate_kbps,
                        "sample_rate_hz": probe.sample_rate_hz,
                        "channels": probe.channels,
                        "container": probe.container,
                    }.items()
                    if value is not None
                }
            )
            if probe.errors:
                is_valid = False
                validation_error = " ".join(probe.errors)
            elif kind == "audio" and probe.audio_codec is None:
                is_valid = False
                validation_error = "File tidak memiliki stream audio."
            elif kind == "visual" and probe.video_codec is None:
                is_valid = False
                validation_error = "File tidak memiliki stream video."

            if is_valid and ffmpeg is not None:
                if kind == "visual":
                    created = media.write_video_thumbnail(path, thumbnail_path, ffmpeg, duration_seconds)
                else:
                    created = media.write_audio_thumbnail(path, thumbnail_path, ffmpeg)
                if created:
                    thumbnail_file = thumbnail_path.name
                else:
                    metadata["thumbnail_error"] = "Thumbnail tidak dapat dibuat dari file ini."

    return ScanItem(
        kind=kind,
        filename=path.name,
        relative_path=relative_path,
        size_bytes=size_bytes,
        sha256=sha256,
        duration_seconds=duration_seconds,
        metadata=metadata,
        is_valid=is_valid,
        validation_error=validation_error,
        thumbnail_file=thumbnail_file,
    )


def scan_folder(
    folder: str | Path,
    thumbnail_dir: str | Path,
    *,
    kinds: list[str] | None = None,
    namespace: str = "default",
    max_files: int = DEFAULT_MAX_FILES,
    ffmpeg: str | None = None,
) -> FolderScanResult:
    """Scan a folder recursively and return one validated item per supported media file.

    ``relative_path`` is prefixed with the asset kind (``visual/...`` or ``audio/...``)
    so audio and visual files with the same name never collide in one project.
    """
    root = Path(folder).expanduser()
    if not str(folder).strip():
        raise ScanError("Folder belum diisi.")
    if not root.exists():
        raise ScanError(f"Folder tidak ditemukan: {root}")
    if not root.is_dir():
        raise ScanError(f"Path bukan folder: {root}")

    selected_kinds = list(kinds) if kinds else list(SUPPORTED_KINDS)
    unknown = [kind for kind in selected_kinds if kind not in SUPPORTED_KINDS]
    if unknown:
        raise ScanError(f"Jenis aset tidak dikenal: {', '.join(unknown)}")

    resolved_root = root.resolve()
    thumbnail_root = Path(thumbnail_dir)
    thumbnail_root.mkdir(parents=True, exist_ok=True)
    executable = ffmpeg if ffmpeg is not None else media.find_ffmpeg()

    candidates, skipped = _collect_candidates(resolved_root, set(selected_kinds), max_files)
    result = FolderScanResult(folder=str(resolved_root), kinds=selected_kinds, skipped_files=skipped)

    for path, kind in candidates:
        relative = path.relative_to(resolved_root).as_posix()
        prefixed = f"{kind}/{relative}"
        result.items.append(
            _scan_item(path, kind, prefixed, resolved_root, thumbnail_root, namespace, executable)
        )

    return result
