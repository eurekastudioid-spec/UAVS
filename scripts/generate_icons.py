"""Generate PNG and ICO desktop icons without third-party dependencies.

Usage: python scripts/generate_icons.py
Outputs to apps/desktop/src-tauri/icons/.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / "apps" / "desktop" / "src-tauri" / "icons"


def _inside_triangle(x: float, y: float) -> bool:
    """Triangle pointing right, centered in a 0..1 square."""
    if x < 0.36 or x > 0.74:
        return False
    max_half_height = (0.74 - x) / (0.74 - 0.36) * 0.24
    return abs(y - 0.5) <= max_half_height


def _rounded_mask(x: float, y: float, radius: float = 0.2) -> bool:
    cx = min(max(x, radius), 1.0 - radius)
    cy = min(max(y, radius), 1.0 - radius)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius**2


def render_rgba(size: int) -> bytes:
    """Create a navy-blue rounded square with an orange play triangle."""
    rows: list[bytes] = []
    for py in range(size):
        row = bytearray()
        for px in range(size):
            x = (px + 0.5) / size
            y = (py + 0.5) / size
            if not _rounded_mask(x, y):
                row.extend((0, 0, 0, 0))
                continue
            # Diagonal gradient from sky blue to deep blue.
            t = min(max((x + y) / 2.0, 0.0), 1.0)
            r = int(56 + (29 - 56) * t)
            g = int(189 + (78 - 189) * t)
            b = int(248 + (216 - 248) * t)
            if _inside_triangle(x, y):
                r, g, b = 251, 146, 60
            elif 0.77 < y < 0.82 and 0.24 < x < 0.76:
                # Thin orange accent line below the mark.
                r, g, b = 251, 146, 60
            row.extend((r, g, b, 255))
        rows.append(b"\x00" + bytes(row))
    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def write_icons() -> None:
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    targets = {
        "32x32.png": 32,
        "128x128.png": 128,
        "128x128@2x.png": 256,
    }
    png_data: dict[int, bytes] = {}
    for name, size in targets.items():
        data = render_rgba(size)
        (ICON_DIR / name).write_bytes(data)
        png_data[size] = data

    ico_sizes = [16, 32, 48, 128, 256]
    images = [(size, render_rgba(size)) for size in ico_sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = bytearray()
    body = bytearray()
    for size, data in images:
        width = 0 if size >= 256 else size
        height = 0 if size >= 256 else size
        entries.extend(struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
        body.extend(data)
    (ICON_DIR / "icon.ico").write_bytes(header + bytes(entries) + bytes(body))
    print(f"Icons written to {ICON_DIR}")


if __name__ == "__main__":
    write_icons()
