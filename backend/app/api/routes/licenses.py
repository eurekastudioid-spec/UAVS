"""License status, plan catalog, and key activation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_organization, get_current_user_optional
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.identity import Organization, User
from app.schemas.auth import (
    LicenseActivateRequest,
    LicensePlanResponse,
    LicenseSummaryResponse,
)
from app.services import licenses

router = APIRouter(prefix="/licenses", tags=["licenses"])


@router.get("/plans", response_model=list[LicensePlanResponse], summary="Daftar paket komersial")
def list_plans() -> list[LicensePlanResponse]:
    return [
        LicensePlanResponse(
            plan=name,
            label=item["label"],
            maxDevices=item["maxDevices"],
            maxProjects=item["maxProjects"],
            maxRendersPerMonth=item["maxRendersPerMonth"],
            features=item["features"],
        )
        for name, item in licenses.PLANS.items()
    ]


@router.get("/current", response_model=LicenseSummaryResponse, summary="Status lisensi organisasi aktif")
def current(
    db: Session = Depends(get_db),
    organization: Organization = Depends(get_current_organization),
    settings: Settings = Depends(get_settings),
) -> LicenseSummaryResponse:
    return LicenseSummaryResponse(**licenses.license_summary(db, organization, settings))


@router.post("/activate", response_model=LicenseSummaryResponse, summary="Aktifkan kunci lisensi")
def activate(
    payload: LicenseActivateRequest,
    db: Session = Depends(get_db),
    organization: Organization = Depends(get_current_organization),
    user: User | None = Depends(get_current_user_optional),
    settings: Settings = Depends(get_settings),
) -> LicenseSummaryResponse:
    try:
        licenses.activate_license(
            db, organization, payload.licenseKey, settings, user_id=user.id if user else None
        )
    except licenses.LicenseError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return LicenseSummaryResponse(**licenses.license_summary(db, organization, settings))
