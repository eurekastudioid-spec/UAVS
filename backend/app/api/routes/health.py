"""System health endpoint backed by a real database query."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.health import DatabaseHealth, HealthResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["system"])


def _read_schema_revision(db: Session) -> str | None:
    try:
        row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
        return str(row[0]) if row else None
    except SQLAlchemyError:
        db.rollback()
        return None


@router.get("/health", response_model=HealthResponse, summary="Status layanan dan database")
def read_health(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    timestamp = datetime.now(UTC)
    database: DatabaseHealth

    try:
        db.execute(text("SELECT 1"))
        dialect = db.get_bind().dialect.name
        revision = _read_schema_revision(db)
        message = None if revision else "Skema database belum dimigrasikan. Jalankan db:upgrade."
        database = DatabaseHealth(
            connected=True, dialect=dialect, schema_revision=revision, message=message
        )
        status = "ok" if revision else "degraded"
    except SQLAlchemyError as exc:
        logger.warning("Health check could not reach the database: %s", exc)
        database = DatabaseHealth(
            connected=False,
            message="Database tidak dapat diakses. Periksa DATABASE_URL dan pastikan server database berjalan.",
        )
        status = "degraded"

    return HealthResponse(
        status=status,
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database=database,
        timestamp=timestamp,
    )
