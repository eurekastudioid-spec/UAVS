"""Shared API dependencies for authentication and organization resolution."""

from __future__ import annotations

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import TokenError, decode_access_token
from app.db.session import get_db
from app.models.identity import Organization, User
from app.services import auth as auth_service
from app.services.workspace import OrganizationNotFoundError, resolve_organization


def _bearer_token(authorization: str | None) -> str | None:
    if authorization is None:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header Authorization harus memakai format Bearer <token>.",
        )
    return token.strip()


def _user_from_token(db: Session, token: str, settings: Settings) -> User:
    try:
        payload = decode_access_token(token, settings.auth_secret)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
        ) from exc
    user = db.get(User, str(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Sesi tidak valid atau pengguna nonaktif."
        )
    token_version = payload.get("ver", 0)
    if (
        isinstance(token_version, bool)
        or not isinstance(token_version, int)
        or token_version != user.token_version
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi sudah tidak berlaku. Silakan masuk lagi.",
        )
    return user


def get_current_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    token = _bearer_token(authorization)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Token login wajib diisi."
        )
    return _user_from_token(db, token, settings)


def get_current_user_optional(
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User | None:
    token = _bearer_token(authorization)
    if token is None:
        return None
    return _user_from_token(db, token, settings)


def get_superadmin(user: User = Depends(get_current_user)) -> User:
    if not user.is_superadmin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Hanya superadmin yang boleh mengakses."
        )
    return user


def get_current_organization(
    x_organization_id: str | None = Header(
        default=None,
        alias="X-Organization-Id",
        description="Opsional. ID organisasi; kosong = organisasi pertama pengguna atau workspace lokal.",
    ),
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Organization:
    token = _bearer_token(authorization)
    if token is None:
        if settings.auth_enforced:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Autentikasi wajib diisi. Kirim header Authorization: Bearer <token>.",
            )
        try:
            return resolve_organization(db, x_organization_id)
        except OrganizationNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organisasi tidak ditemukan.",
            ) from exc

    user = _user_from_token(db, token, settings)
    try:
        organization, _role = auth_service.resolve_user_organization(db, user, x_organization_id)
    except auth_service.OrganizationAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    # Mark the instance so plan limits apply to authenticated cloud requests only.
    organization._request_authenticated = True  # type: ignore[attr-defined]
    return organization
