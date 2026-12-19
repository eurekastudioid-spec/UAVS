"""Shared pytest fixtures. Every test uses its own SQLite database file."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import build_engine, get_db
from app.main import app
from app.services import devices as device_service
from app.services import render_queue, youtube_queue


@pytest.fixture
def db_engine(tmp_path) -> Generator[Engine, None, None]:
    import app.models  # noqa: F401  (register every table)

    engine = build_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    with Session(db_engine, expire_on_commit=False) as session:
        yield session


@pytest.fixture
def migrated_db_engine(db_engine: Engine) -> Engine:
    """Mark the test database as migrated so the health check reports ok."""
    with db_engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        connection.execute(text("INSERT INTO alembic_version (version_num) VALUES ('testrev')"))
    return db_engine


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        thumbnail_dir=tmp_path / "thumbnails",
        audio_cache_dir=tmp_path / "audio-cache",
        render_output_dir=tmp_path / "renders",
        ffmpeg_path=None,
        google_oauth_client_id="test-client-id",
        google_oauth_client_secret="test-client-secret",
        google_oauth_redirect_uri="http://testserver/api/v1/youtube/oauth/callback",
        youtube_token_key="test-token-key",
        youtube_poll_seconds=0.05,
    )


def _client_for(session: Session, settings: Settings, engine: Engine) -> TestClient:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    render_queue.start_worker(session_factory=factory, settings=settings)
    youtube_queue.start_worker(session_factory=factory, settings=settings)
    device_service.start_command_watchdog(settings=settings, session_factory=factory)

    def override_get_db() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


@pytest.fixture
def client(db_session: Session, test_settings: Settings, db_engine: Engine) -> Generator[TestClient, None, None]:
    with _client_for(db_session, test_settings, db_engine) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def migrated_client(
    migrated_db_engine: Engine, db_session: Session, test_settings: Settings
) -> Generator[TestClient, None, None]:
    with _client_for(db_session, test_settings, migrated_db_engine) as test_client:
        yield test_client
    app.dependency_overrides.clear()
