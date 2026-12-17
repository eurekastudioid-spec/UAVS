"""Asset scanner package (FASE 1)."""

from engine.scanner.media import find_ffmpeg
from engine.scanner.scanner import (
    AUDIO_EXTENSIONS,
    VISUAL_EXTENSIONS,
    FolderScanResult,
    ScanError,
    ScanItem,
    ScanLimitExceeded,
    classify_extension,
    scan_folder,
)

__all__ = [
    "AUDIO_EXTENSIONS",
    "VISUAL_EXTENSIONS",
    "FolderScanResult",
    "ScanError",
    "ScanItem",
    "ScanLimitExceeded",
    "classify_extension",
    "find_ffmpeg",
    "scan_folder",
]
