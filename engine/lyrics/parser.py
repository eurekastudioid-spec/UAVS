"""Parse LRC, SRT, and plain TXT lyrics into timed segments."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

LRC_TIMESTAMP = re.compile(r"\[(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]")
SRT_TIME = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*"
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
DEFAULT_LAST_SEGMENT_MS = 5000


class LyricsParseError(Exception):
    """The lyrics text cannot be parsed for the requested source type."""


@dataclass
class ParsedLyricSegment:
    start_ms: int
    end_ms: int
    text: str
    words: list[dict] = field(default_factory=list)


def _fraction_ms(value: str | None) -> int:
    if not value:
        return 0
    if len(value) == 1:
        return int(value) * 100
    if len(value) == 2:
        return int(value) * 10
    return int(value[:3])


def _normalize_newlines(raw_text: str) -> str:
    return raw_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def parse_lrc(raw_text: str) -> list[ParsedLyricSegment]:
    entries: list[tuple[int, str]] = []
    for line in _normalize_newlines(raw_text).splitlines():
        matches = list(LRC_TIMESTAMP.finditer(line))
        if not matches:
            continue
        text = LRC_TIMESTAMP.sub("", line).strip()
        if not text:
            continue
        for match in matches:
            minutes, seconds, fraction = match.groups()
            start_ms = int(minutes) * 60_000 + int(seconds) * 1000 + _fraction_ms(fraction)
            entries.append((start_ms, text))
    entries.sort(key=lambda item: item[0])
    segments: list[ParsedLyricSegment] = []
    for index, (start_ms, text) in enumerate(entries):
        if index + 1 < len(entries):
            end_ms = entries[index + 1][0]
        else:
            end_ms = start_ms + DEFAULT_LAST_SEGMENT_MS
        if end_ms <= start_ms:
            end_ms = start_ms + 1
        segments.append(ParsedLyricSegment(start_ms=start_ms, end_ms=end_ms, text=text))
    return segments


def parse_srt(raw_text: str) -> list[ParsedLyricSegment]:
    blocks = re.split(r"\n\s*\n", _normalize_newlines(raw_text).strip())
    segments: list[ParsedLyricSegment] = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        time_index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if time_index is None:
            continue
        match = SRT_TIME.search(lines[time_index])
        if match is None:
            continue
        h1, m1, s1, f1, h2, m2, s2, f2 = match.groups()
        start_ms = int(h1) * 3_600_000 + int(m1) * 60_000 + int(s1) * 1000 + _fraction_ms(f1)
        end_ms = int(h2) * 3_600_000 + int(m2) * 60_000 + int(s2) * 1000 + _fraction_ms(f2)
        text = " ".join(lines[time_index + 1 :]).strip()
        if not text:
            continue
        if end_ms <= start_ms:
            end_ms = start_ms + 1
        segments.append(ParsedLyricSegment(start_ms=start_ms, end_ms=end_ms, text=text))
    segments.sort(key=lambda item: item.start_ms)
    return segments


def parse_txt(raw_text: str) -> list[ParsedLyricSegment]:
    lines = [line.strip() for line in _normalize_newlines(raw_text).splitlines() if line.strip()]
    return [ParsedLyricSegment(start_ms=0, end_ms=0, text=line) for line in lines]


def parse_lyrics(source_type: str, raw_text: str) -> list[ParsedLyricSegment]:
    kind = source_type.lower()
    if kind == "lrc":
        return parse_lrc(raw_text)
    if kind == "srt":
        return parse_srt(raw_text)
    if kind == "txt":
        return parse_txt(raw_text)
    raise LyricsParseError("Tipe sumber lirik harus lrc, srt, atau txt.")
