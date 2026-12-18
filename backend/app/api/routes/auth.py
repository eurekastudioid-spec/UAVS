"""Authentication endpoints: register, login, logout, and current account."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization, get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.identity import Organization, User
from app.schemas.auth import (
    AuthLoginRequest,
    AuthMeResponse,
    AuthRegisterRequest,
    AuthResponse,
    LicenseSummaryResponse,
    OrganizationResponse,
    UserResponse,
)
from app.services import auth as auth_service
from app.services import licenses

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        displayName=user.display_name,
        isActive=user.is_active,
        isSuperadmin=user.is_superadmin,
        createdAt=user.created_at,
    )


def _organization_response(organization: Organization, role: str) -> OrganizationResponse:
    return OrganizationResponse(
        id=organization.id,
        name=organization.name,
        slug=organization.slug,
        plan=organization.plan,
        role=role,
    )


def _auth_response(
    db: Session,
    user: User,
    organization: Organization,
    role: str,
    token: str,
    expires_in: int,
    settings: Settings,
) -> AuthResponse:
    memberships = auth_service.organizations_for_user(db, user)
    summary = licenses.license_summary(db, organization, settings)
    return AuthResponse(
        token=token,
        expiresInSeconds=expires_in,
        user=_user_response(user),
        organization=_organization_response(organization, role),
        organizations=[_organization_response(org, item_role) for org, item_role in memberships],
        license=LicenseSummaryResponse(**summary),
    )


@router.post("/register", response_model=AuthResponse, status_code=201, summary="Daftar akun dan organisasi")
def register(
    payload: AuthRegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    try:
        user, organization, token, expires_in = auth_service.register_user(
            db,
            email=payload.email,
            password=payload.password,
            display_name=payload.displayName,
            organization_name=payload.organizationName,
            settings=settings,
        )
    except auth_service.EmailAlreadyExistsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return _auth_response(db, user, organization, "owner", token, expires_in, settings)


@router.post("/login", response_model=AuthResponse, summary="Masuk dengan email dan kata sandi")
def login(
    payload: AuthLoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    try:
        user = auth_service.authenticate_user(
            db, email=payload.email, password=payload.password, settings=settings
        )
    except auth_service.InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    organization, role = auth_service.resolve_user_organization(db, user, None)
    token, expires_in = auth_service.issue_token(user, settings)
    return _auth_response(db, user, organization, role, token, expires_in, settings)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Keluar dan cabut semua token pengguna",
)
def logout(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    auth_service.revoke_tokens(db, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=AuthMeResponse, summary="Akun dan lisensi organisasi aktif")
def me(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    organization: Organization = Depends(get_current_organization),
    settings: Settings = Depends(get_settings),
) -> AuthMeResponse:
    memberships = auth_service.organizations_for_user(db, user)
    role = next((item_role for org, item_role in memberships if org.id == organization.id), "member")
    return AuthMeResponse(
        user=_user_response(user),
        organization=_organization_response(organization, role),
        organizations=[_organization_response(org, item_role) for org, item_role in memberships],
        license=LicenseSummaryResponse(**licenses.license_summary(db, organization, settings)),
    )
