"""In-process YouTube upload worker (PHASE 7)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import SessionLocal
from app.services import youtube as youtube_service

_wakeup = threading.Event()
_worker_thread: threading.Thread | None = None
_lock = threading.Lock()
_session_factory: Callable[[], Session] | None = None
_settings: Settings | None = None


def _resolved_session_factory() -> Callable[[], Session]:
    return _session_factory if _session_factory is not None else SessionLocal


def _resolved_settings() -> Settings:
    return _settings if _settings is not None else get_settings()


def _worker() -> None:
    while True:
        try:
            upload_id = youtube_service.next_upload_id(_resolved_session_factory())
            if upload_id is not None:
                youtube_service.process_upload(
                    upload_id,
                    _resolved_settings(),
                    session_factory=_resolved_session_factory(),
                )
                continue
        except Exception:  # pragma: no cover - defensive
            pass
        _wakeup.wait(timeout=max(0.05, float(_resolved_settings().youtube_poll_seconds)))
        _wakeup.clear()


def start_worker(
    session_factory: Callable[[], Session] | None = None,
    settings: Settings | None = None,
) -> None:
    global _worker_thread, _session_factory, _settings
    with _lock:
        if session_factory is not None:
            _session_factory = session_factory
        if settings is not None:
            _settings = settings
        if _worker_thread is None or not _worker_thread.is_alive():
            factory = _resolved_session_factory()
            with suppress(Exception), factory() as db:  # pragma: no cover - defensive
                youtube_service.recover_stuck_uploads(db)
            _worker_thread = threading.Thread(target=_worker, name="youtube-worker", daemon=True)
            _worker_thread.start()


def notify() -> None:
    if _worker_thread is None or not _worker_thread.is_alive():
        start_worker()
    _wakeup.set()


def recover_stuck_uploads(
    db_or_session_factory: Any = None,
    *,
    session_factory: Callable[[], Session] | None = None,
    db: Session | None = None,
    older_than_seconds: float = 0,
) -> int:
    if db is not None:
        return youtube_service.recover_stuck_uploads(db, older_than_seconds=older_than_seconds)
    if isinstance(db_or_session_factory, Session):
        return youtube_service.recover_stuck_uploads(
            db_or_session_factory, older_than_seconds=older_than_seconds
        )
    factory = (
        session_factory
        if session_factory is not None
        else db_or_session_factory
        if callable(db_or_session_factory)
        else _resolved_session_factory()
    )
    with factory() as session:
        return youtube_service.recover_stuck_uploads(
            session, older_than_seconds=older_than_seconds
        )


