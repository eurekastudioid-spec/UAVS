"""Admin CLI. Run from the backend folder:

    python -m app.cli create-admin --email admin@example.com --password "secret123" --name Admin
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.identity import AuditLog, License, Membership, Organization, User
from app.services.auth import normalize_email

ADMIN_ORG_SLUG = "administrasi"


def _ensure_admin_organization(db, user: User) -> None:
    organization = db.scalar(select(Organization).where(Organization.slug == ADMIN_ORG_SLUG))
    if organization is None:
        organization = Organization(name="Administrasi", slug=ADMIN_ORG_SLUG, plan="enterprise")
        db.add(organization)
        db.flush()
        db.add(License(organization_id=organization.id, plan="enterprise", status="active", max_devices=1000))
    if db.scalar(
        select(Membership.id).where(
            Membership.user_id == user.id, Membership.organization_id == organization.id
        )
    ) is None:
        db.add(Membership(user_id=user.id, organization_id=organization.id, role="owner"))
    db.flush()


def _create_admin(email: str, password: str, name: str) -> int:
    email = normalize_email(email)
    if len(password) < 8:
        print("Kata sandi minimal 8 karakter.", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            if existing.is_superadmin:
                print(f"Superadmin sudah ada: {existing.email}")
                return 0
            existing.is_superadmin = True
            existing.is_active = True
            existing.password_hash = hash_password(password)
            _ensure_admin_organization(db, existing)
            db.add(
                AuditLog(
                    user_id=existing.id,
                    action="admin.promoted",
                    entity_type="user",
                    entity_id=existing.id,
                    details={"email": email},
                )
            )
            db.commit()
            print(f"Pengguna dipromosikan menjadi superadmin: {existing.email}")
            return 0
        user = User(
            email=email,
            display_name=name.strip() or "Superadmin",
            password_hash=hash_password(password),
            is_active=True,
            is_superadmin=True,
        )
        db.add(user)
        db.flush()
        _ensure_admin_organization(db, user)
        db.add(
            AuditLog(
                user_id=user.id,
                action="admin.created",
                entity_type="user",
                entity_id=user.id,
                details={"email": email},
            )
        )
        db.commit()
        print(f"Superadmin dibuat: {user.email} ({user.id})")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create_admin = subparsers.add_parser("create-admin", help="Buat atau promosikan superadmin")
    create_admin.add_argument("--email", required=True)
    create_admin.add_argument("--password", required=True)
    create_admin.add_argument("--name", default="Superadmin")
    args = parser.parse_args(argv)
    if args.command == "create-admin":
        return _create_admin(args.email, args.password, args.name)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
