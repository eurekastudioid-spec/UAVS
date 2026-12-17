"""Workspace resolution: which organization owns the data in a request.

PHASE 1 has no authentication yet. Requests without ``X-Organization-Id`` use a
local workspace that is created on first use. Requests with the header use that
organization, so data of different organizations stays separated by queries.
This is data isolation, not an authentication boundary.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.identity import AuditLog, Membership, Organization, User

LOCAL_ORG_SLUG = "local"
LOCAL_ORG_NAME = "Studio Lokal"
LOCAL_USER_EMAIL = "owner@localhost"
LOCAL_USER_NAME = "Pemilik Lokal"


class OrganizationNotFoundError(Exception):
    """Raised when an explicit organization header does not match a record."""


def _get_or_create_local_user(db: Session) -> User:
    user = db.scalar(select(User).where(User.email == LOCAL_USER_EMAIL))
    if user is not None:
        return user

    user = User(email=LOCAL_USER_EMAIL, display_name=LOCAL_USER_NAME)
    db.add(user)
    db.flush()
    return user


def _ensure_membership(db: Session, user: User, organization: Organization) -> None:
    membership = db.scalar(
        select(Membership).where(
            Membership.user_id == user.id, Membership.organization_id == organization.id
        )
    )
    if membership is None:
        db.add(Membership(user_id=user.id, organization_id=organization.id, role="owner"))


def _get_or_create_builtin_presets(db: Session, organization: Organization) -> None:
    # Imported here to avoid a circular import between services.
    from app.services.presets import seed_builtin_presets

    seed_builtin_presets(db, organization)


def resolve_organization(db: Session, organization_id: str | None) -> Organization:
    """Return the organization for a request or raise OrganizationNotFoundError."""
    requested = (organization_id or "").strip()
    if requested:
        organization = db.get(Organization, requested)
        if organization is None:
            raise OrganizationNotFoundError(requested)
        return organization

    organization = db.scalar(select(Organization).where(Organization.slug == LOCAL_ORG_SLUG))
    if organization is not None:
        return organization

    try:
        organization = Organization(name=LOCAL_ORG_NAME, slug=LOCAL_ORG_SLUG, plan="local")
        db.add(organization)
        db.flush()
        user = _get_or_create_local_user(db)
        _ensure_membership(db, user, organization)
        _get_or_create_builtin_presets(db, organization)
        db.add(
            AuditLog(
                organization_id=organization.id,
                user_id=user.id,
                action="workspace.bootstrap",
                entity_type="organization",
                entity_id=organization.id,
                details={"slug": LOCAL_ORG_SLUG},
            )
        )
        db.commit()
        return organization
    except IntegrityError:
        # Another request created the local workspace at the same moment.
        db.rollback()
        organization = db.scalar(select(Organization).where(Organization.slug == LOCAL_ORG_SLUG))
        if organization is None:
            raise
        return organization
