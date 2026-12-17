"""Lyrics & Karaoke service (PHASE 6)."""

from __future__ import annotations

from engine.lyrics import LyricsParseError, parse_lyrics
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import AuditLog, Organization
from app.models.lyrics import Lyrics, LyricsSegment
from app.models.projects import Project
from app.schemas.lyrics import (
    LyricsCreate,
    LyricsResponse,
    LyricsSegmentResponse,
    LyricsSegmentsReplace,
    LyricsUpdate,
)


class LyricsServiceError(Exception):
    """Invalid lyrics operation."""


class LyricsNotFoundError(Exception):
    """The lyrics document does not exist or belongs to another project."""


def _audit(
    db: Session,
    organization: Organization,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            organization_id=organization.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
        )
    )


def _segments(db: Session, lyrics: Lyrics) -> list[LyricsSegment]:
    return list(
        db.scalars(
            select(LyricsSegment)
            .where(LyricsSegment.lyrics_id == lyrics.id)
            .order_by(LyricsSegment.position)
        ).all()
    )


def _to_response(db: Session, lyrics: Lyrics) -> LyricsResponse:
    segments = _segments(db, lyrics)
    return LyricsResponse(
        id=lyrics.id,
        projectId=lyrics.project_id,
        title=lyrics.title,
        sourceType=lyrics.source_type,  # type: ignore[arg-type]
        language=lyrics.language,
        rawText=lyrics.raw_text,
        segments=[
            LyricsSegmentResponse(
                id=segment.id,
                position=segment.position,
                startMs=segment.start_ms,
                endMs=segment.end_ms,
                text=segment.text,
                words=segment.words or [],
            )
            for segment in segments
        ],
        createdAt=lyrics.created_at,
        updatedAt=lyrics.updated_at,
    )


def get_lyrics(db: Session, project: Project, lyrics_id: str) -> Lyrics:
    lyrics = db.get(Lyrics, lyrics_id)
    if lyrics is None or lyrics.project_id != project.id:
        raise LyricsNotFoundError(lyrics_id)
    return lyrics


def list_lyrics(db: Session, project: Project) -> list[LyricsResponse]:
    rows = list(
        db.scalars(
            select(Lyrics).where(Lyrics.project_id == project.id).order_by(Lyrics.created_at)
        ).all()
    )
    return [_to_response(db, row) for row in rows]


def get_lyrics_response(db: Session, project: Project, lyrics_id: str) -> LyricsResponse:
    return _to_response(db, get_lyrics(db, project, lyrics_id))


def create_lyrics(
    db: Session, organization: Organization, project: Project, payload: LyricsCreate
) -> LyricsResponse:
    raw_text = payload.rawText.strip()
    try:
        parsed = parse_lyrics(payload.sourceType, raw_text) if raw_text else []
    except LyricsParseError as exc:
        raise LyricsServiceError(str(exc)) from exc
    if raw_text and payload.sourceType in {"lrc", "srt"} and not parsed:
        raise LyricsServiceError("Tidak ada segmen lirik yang dapat dibaca dari teks tersebut.")
    lyrics = Lyrics(
        project_id=project.id,
        title=payload.title,
        source_type=payload.sourceType,
        language=payload.language.strip() if payload.language else None,
        raw_text=raw_text or None,
    )
    db.add(lyrics)
    db.flush()
    for position, segment in enumerate(parsed):
        db.add(
            LyricsSegment(
                lyrics_id=lyrics.id,
                position=position,
                start_ms=segment.start_ms,
                end_ms=segment.end_ms,
                text=segment.text,
                words=segment.words,
            )
        )
    _audit(
        db,
        organization,
        "lyrics.created",
        "lyrics",
        lyrics.id,
        {"title": lyrics.title, "sourceType": lyrics.source_type, "segments": len(parsed)},
    )
    db.commit()
    db.refresh(lyrics)
    return _to_response(db, lyrics)


def update_lyrics(
    db: Session,
    organization: Organization,
    project: Project,
    lyrics: Lyrics,
    payload: LyricsUpdate,
) -> LyricsResponse:
    changes: dict[str, object] = {}
    if payload.title is not None and payload.title != lyrics.title:
        lyrics.title = payload.title
        changes["title"] = lyrics.title
    if "language" in payload.model_fields_set:
        language = payload.language.strip() if payload.language else None
        if language != lyrics.language:
            lyrics.language = language
            changes["language"] = lyrics.language
    if changes:
        _audit(db, organization, "lyrics.updated", "lyrics", lyrics.id, changes)
        db.commit()
        db.refresh(lyrics)
    return _to_response(db, lyrics)


def replace_segments(
    db: Session,
    organization: Organization,
    project: Project,
    lyrics: Lyrics,
    payload: LyricsSegmentsReplace,
) -> LyricsResponse:
    for index, segment in enumerate(payload.segments):
        if segment.endMs < segment.startMs:
            raise LyricsServiceError(
                f"Segmen {index + 1}: waktu selesai harus sama atau setelah waktu mulai."
            )
    existing = _segments(db, lyrics)
    for segment in existing:
        db.delete(segment)
    db.flush()
    ordered = sorted(payload.segments, key=lambda item: (item.startMs, item.endMs))
    for position, segment in enumerate(ordered):
        db.add(
            LyricsSegment(
                lyrics_id=lyrics.id,
                position=position,
                start_ms=segment.startMs,
                end_ms=segment.endMs,
                text=segment.text,
                words=segment.words,
            )
        )
    _audit(
        db,
        organization,
        "lyrics.segments.updated",
        "lyrics",
        lyrics.id,
        {"segments": len(ordered)},
    )
    db.commit()
    db.refresh(lyrics)
    return _to_response(db, lyrics)


def delete_lyrics(
    db: Session, organization: Organization, project: Project, lyrics: Lyrics
) -> None:
    lyrics_id = lyrics.id
    title = lyrics.title
    db.delete(lyrics)
    _audit(db, organization, "lyrics.deleted", "lyrics", lyrics_id, {"title": title})
    db.commit()
