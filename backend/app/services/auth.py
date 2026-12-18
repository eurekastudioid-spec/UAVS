"""User registration, login, and organization membership resolution."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.identity import AuditLog, Membership, Organization, User
from app.services import licenses
from app.services.presets import seed_builtin_presets


class AuthError(Exception):
    """Base class for authentication and account errors."""


class EmailAlreadyExistsError(AuthError):
    pass


class InvalidCredentialsError(AuthError):
    pass


class OrganizationAccessError(AuthError):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:80] or "organisasi"


def _unique_slug(db: Session, name: str) -> str:
    base = _slugify(name)
    candidate = base
    index = 2
    while db.scalar(select(Organization.id).where(Organization.slug == candidate)) is not None:
        suffix = f"-{index}"
        candidate = f"{base[: 100 - len(suffix)]}{suffix}"
        index += 1
    return candidate


def register_user(
    db: Session,
    *,
    email: str,
    password: str,
    display_name: str,
    organization_name: str,
    settings: Settings,
) -> tuple[User, Organization, str, int]:
    normalized = normalize_email(email)
    if db.scalar(select(User.id).where(User.email == normalized)) is not None:
        raise EmailAlreadyExistsError("Email sudah terdaftar.")

    user = User(
        email=normalized,
        password_hash=hash_password(password),
        display_name=display_name.strip(),
        is_active=True,
    )
    db.add(user)
    db.flush()

    organization = Organization(
        name=organization_name.strip(),
        slug=_unique_slug(db, organization_name),
        plan=licenses.TRIAL_PLAN,
    )
    db.add(organization)
    db.flush()

    db.add(Membership(user_id=user.id, organization_id=organization.id, role="owner"))
    licenses.create_trial_license(db, organization, settings)
    seed_builtin_presets(db, organization)
    licenses.record_audit(
        db,
        action="auth.registered",
        organization_id=organization.id,
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        details={"organization": organization.name},
    )
    db.commit()
    db.refresh(user)
    db.refresh(organization)
    token, expires_in = issue_token(user, settings)
    return user, organization, token, expires_in


def authenticate_user(db: Session, *, email: str, password: str, settings: Settings) -> User:
    normalized = normalize_email(email)
    user = db.scalar(select(User).where(User.email == normalized))
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise InvalidCredentialsError("Email atau kata sandi salah.")
    memberships = list(
        db.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    )
    db.add(
        AuditLog(
            organization_id=memberships[0].organization_id if memberships else None,
            user_id=user.id,
            action="auth.login",
            entity_type="user",
            entity_id=user.id,
            details={},
        )
    )
    db.commit()
    return user


def organizations_for_user(db: Session, user: User) -> list[tuple[Organization, str]]:
    rows = db.execute(
        select(Organization, Membership.role)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id)
        .order_by(Membership.created_at.asc(), Organization.name.asc())
    ).all()
    return [(organization, role) for organization, role in rows]


def resolve_user_organization(
    db: Session, user: User, organization_id: str | None
) -> tuple[Organization, str]:
    rows = organizations_for_user(db, user)
    if not rows:
        raise OrganizationAccessError("Pengguna belum terdaftar di organisasi mana pun.")
    requested = (organization_id or "").strip()
    if requested:
        for organization, role in rows:
            if organization.id == requested:
                return organization, role
        raise OrganizationAccessError("Tidak punya akses ke organisasi ini.")
    return rows[0]


def issue_token(user: User, settings: Settings) -> tuple[str, int]:
    return create_access_token(
        user.id,
        settings.auth_secret,
        settings.auth_token_ttl_hours,
        token_version=user.token_version,
    )


def revoke_tokens(db: Session, user: User) -> int:
    """Invalidate every existing token for the user by increasing the token version."""
    user.token_version = (user.token_version or 0) + 1
    memberships = list(db.scalars(select(Membership).where(Membership.user_id == user.id)).all())
    db.add(
        AuditLog(
            organization_id=memberships[0].organization_id if memberships else None,
            user_id=user.id,
            action="auth.logout",
            entity_type="user",
            entity_id=user.id,
            details={"tokenVersion": user.token_version},
        )
    )
    db.commit()
    db.refresh(user)
    return user.token_version
