"""In-process render queue worker (PHASE 4)."""

from __future__ import annotations

import contextlib
import queue
import threading
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import SessionLocal
from app.services import render as render_service

_job_queue: queue.Queue[str] = queue.Queue()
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
        job_id = _job_queue.get()
        try:
            render_service.process_render_job(
                job_id,
                _resolved_settings(),
                session_factory=_resolved_session_factory(),
            )
        except Exception as exc:  # pragma: no cover - defensive
            with contextlib.suppress(Exception):
                render_service.mark_job_failed(
                    job_id,
                    f"Worker render error: {exc}",
                    session_factory=_resolved_session_factory(),
                )
        finally:
            _job_queue.task_done()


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
        if _worker_thread is not None and _worker_thread.is_alive():
            return
        _worker_thread = threading.Thread(target=_worker, name="render-worker", daemon=True)
        _worker_thread.start()


def enqueue(job_id: str) -> None:
    if _worker_thread is None or not _worker_thread.is_alive():
        start_worker()
    _job_queue.put(job_id)
