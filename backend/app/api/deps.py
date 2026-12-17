"""Shared API dependencies."""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.identity import Organization
from app.services.workspace import OrganizationNotFoundError, resolve_organization


def get_current_organization(
    x_organization_id: str | None = Header(
        default=None,
        alias="X-Organization-Id",
        description="Opsional. ID organisasi; kosong = workspace lokal.",
    ),
    db: Session = Depends(get_db),
) -> Organization:
    try:
        return resolve_organization(db, x_organization_id)
    except OrganizationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organisasi tidak ditemukan.",
        ) from exc
