"""PHASE 9 tests: auth, organizations, licenses, limits, admin API, device validation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import hash_password
from app.models.identity import AuditLog, License, Membership, Organization, User


def _register(client: TestClient, email: str, org: str = "Studio A") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "rahasia123",
            "displayName": "Pemilik",
            "organizationName": org,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_superadmin(db_session: Session, email: str = "admin@example.com") -> User:
    user = User(
        email=email,
        display_name="Superadmin",
        password_hash=hash_password("adminpass123"),
        is_active=True,
        is_superadmin=True,
    )
    organization = Organization(name="Administrasi", slug="administrasi", plan="enterprise")
    db_session.add(user)
    db_session.add(organization)
    db_session.flush()
    db_session.add(Membership(user_id=user.id, organization_id=organization.id, role="owner"))
    db_session.add(
        License(organization_id=organization.id, plan="enterprise", status="active", max_devices=1000)
    )
    db_session.commit()
    db_session.refresh(user)
    return user


def _admin_login(client: TestClient, email: str = "admin@example.com") -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "adminpass123"})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def test_register_login_and_me_create_trial_license(client: TestClient) -> None:
    registered = _register(client, "owner@studio.test")
    assert registered["tokenType"] == "bearer"
    assert registered["organization"]["role"] == "owner"
    assert registered["license"]["plan"] == "pro"
    assert registered["license"]["status"] == "trialing"
    assert registered["license"]["valid"] is True
    assert registered["license"]["maxDevices"] == 3

    login = client.post(
        "/api/v1/auth/login", json={"email": "OWNER@studio.test", "password": "rahasia123"}
    )
    assert login.status_code == 200, login.text
    assert login.json()["user"]["id"] == registered["user"]["id"]

    wrong = client.post(
        "/api/v1/auth/login", json={"email": "owner@studio.test", "password": "salah-sekali"}
    )
    assert wrong.status_code == 401

    me = client.get("/api/v1/auth/me", headers=_auth(registered["token"]))
    assert me.status_code == 200, me.text
    assert me.json()["license"]["usage"]["projects"] == 0

    duplicate = client.post(
        "/api/v1/auth/register",
        json={
            "email": "owner@studio.test",
            "password": "rahasia123",
            "displayName": "Lain",
            "organizationName": "Studio B",
        },
    )
    assert duplicate.status_code == 409


def test_auth_required_rejects_missing_token_and_isolates_organizations(
    client: TestClient, test_settings: Settings
) -> None:
    test_settings.auth_required = True
    assert client.get("/api/v1/projects").status_code == 401
    assert client.get("/api/v1/projects", headers=_auth("bukan-token")).status_code == 401

    first = _register(client, "a@studio.test", "Studio A")
    second = _register(client, "b@studio.test", "Studio B")

    created = client.post(
        "/api/v1/projects", json={"name": "Proyek A"}, headers=_auth(first["token"])
    )
    assert created.status_code == 201, created.text

    listed_a = client.get("/api/v1/projects", headers=_auth(first["token"]))
    assert listed_a.status_code == 200
    assert [item["name"] for item in listed_a.json()["items"]] == ["Proyek A"]

    listed_b = client.get("/api/v1/projects", headers=_auth(second["token"]))
    assert listed_b.status_code == 200
    assert listed_b.json()["items"] == []

    cross = client.get(
        "/api/v1/projects",
        headers={**_auth(second["token"]), "X-Organization-Id": first["organization"]["id"]},
    )
    assert cross.status_code == 403

    other = client.get(f"/api/v1/projects/{created.json()['id']}", headers=_auth(second["token"]))
    assert other.status_code == 404


def test_auth_is_enforced_outside_development_and_test(
    client: TestClient, test_settings: Settings
) -> None:
    test_settings.auth_required = False
    test_settings.app_env = "development"
    assert client.get("/api/v1/projects").status_code == 200

    for env in ("production", "staging"):
        test_settings.app_env = env
        assert test_settings.auth_enforced is True
        assert client.get("/api/v1/projects").status_code == 401
        assert client.get("/api/v1/projects", headers=_auth("bukan-token")).status_code == 401

    test_settings.app_env = "test"
    assert test_settings.auth_enforced is False
    assert client.get("/api/v1/projects").status_code == 200


def test_logout_revokes_existing_tokens_immediately(
    client: TestClient, db_session: Session
) -> None:
    registered = _register(client, "logout@studio.test", "Studio Logout")
    first_token = registered["token"]
    second_login = client.post(
        "/api/v1/auth/login", json={"email": "logout@studio.test", "password": "rahasia123"}
    )
    assert second_login.status_code == 200, second_login.text
    second_token = second_login.json()["token"]

    assert client.get("/api/v1/auth/me", headers=_auth(first_token)).status_code == 200
    assert client.get("/api/v1/auth/me", headers=_auth(second_token)).status_code == 200

    without_token = client.post("/api/v1/auth/logout")
    assert without_token.status_code == 401

    logout = client.post("/api/v1/auth/logout", headers=_auth(first_token))
    assert logout.status_code == 204
    logout_audit = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "auth.logout")
    ).all()
    assert len(logout_audit) == 1
    assert logout_audit[0].details == {"tokenVersion": 1}

    # Every token issued before logout stops working, including other sessions.
    for old_token in (first_token, second_token):
        me = client.get("/api/v1/auth/me", headers=_auth(old_token))
        assert me.status_code == 401
        assert "tidak berlaku" in me.json()["detail"]
        projects = client.get("/api/v1/projects", headers=_auth(old_token))
        assert projects.status_code == 401

    # Logging in again issues a new token at the new version; old tokens stay invalid.
    relogin = client.post(
        "/api/v1/auth/login", json={"email": "logout@studio.test", "password": "rahasia123"}
    )
    assert relogin.status_code == 200, relogin.text
    new_token = relogin.json()["token"]
    assert new_token != first_token
    assert client.get("/api/v1/auth/me", headers=_auth(new_token)).status_code == 200
    assert client.get("/api/v1/auth/me", headers=_auth(first_token)).status_code == 401
    assert client.post("/api/v1/auth/logout", headers=_auth(first_token)).status_code == 401


def test_admin_license_flow_and_activation(client: TestClient, db_session: Session) -> None:
    owner = _register(client, "owner@studio.test", "Studio Lisensi")
    org_id = owner["organization"]["id"]

    forbidden = client.post(
        "/api/v1/admin/licenses",
        json={"organizationId": org_id, "plan": "pro"},
        headers=_auth(owner["token"]),
    )
    assert forbidden.status_code == 403

    _make_superadmin(db_session)
    admin_token = _admin_login(client)

    created = client.post(
        "/api/v1/admin/licenses",
        json={"organizationId": org_id, "plan": "personal", "expiresInDays": 30},
        headers=_auth(admin_token),
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    key = payload["licenseKey"]
    assert key.startswith("SATSET-")
    assert payload["license"]["status"] == "inactive"
    license_id = payload["license"]["id"]

    bad_key = client.post(
        "/api/v1/licenses/activate",
        json={"licenseKey": "SATSET-AAAA-BBBB-CCCC-DDDD"},
        headers=_auth(owner["token"]),
    )
    assert bad_key.status_code == 400

    activated = client.post(
        "/api/v1/licenses/activate", json={"licenseKey": key}, headers=_auth(owner["token"])
    )
    assert activated.status_code == 200, activated.text
    assert activated.json()["plan"] == "personal"
    assert activated.json()["status"] == "active"
    assert activated.json()["maxDevices"] == 1
    assert activated.json()["expiresAt"] is not None

    licenses_list = client.get("/api/v1/admin/licenses", headers=_auth(admin_token))
    assert licenses_list.status_code == 200
    assert "licenseKeyHash" not in licenses_list.text

    revoked = client.patch(
        f"/api/v1/admin/licenses/{license_id}",
        json={"status": "revoked"},
        headers=_auth(admin_token),
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"

    current = client.get("/api/v1/licenses/current", headers=_auth(owner["token"]))
    assert current.status_code == 200
    assert current.json()["status"] == "revoked"
    assert current.json()["valid"] is False

    blocked = client.post(
        "/api/v1/projects", json={"name": "Diblokir"}, headers=_auth(owner["token"])
    )
    assert blocked.status_code == 403


def test_plan_usage_limits_and_device_activation(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    owner = _register(client, "limit@studio.test", "Studio Batas")
    org_id = owner["organization"]["id"]
    _make_superadmin(db_session)
    admin_token = _admin_login(client)

    # Free plan: max 1 device, 3 projects.
    created = client.post(
        "/api/v1/admin/licenses",
        json={"organizationId": org_id, "plan": "free"},
        headers=_auth(admin_token),
    )
    key = created.json()["licenseKey"]
    assert (
        client.post(
            "/api/v1/licenses/activate", json={"licenseKey": key}, headers=_auth(owner["token"])
        ).status_code
        == 200
    )

    device = client.post(
        "/api/v1/devices/register",
        json={"name": "PC 1", "fingerprint": "fp-limit-1", "platform": "windows"},
        headers=_auth(owner["token"]),
    )
    assert device.status_code == 201, device.text
    second_device = client.post(
        "/api/v1/devices/register",
        json={"name": "PC 2", "fingerprint": "fp-limit-2", "platform": "windows"},
        headers=_auth(owner["token"]),
    )
    assert second_device.status_code == 403

    device_id = device.json()["device"]["id"]
    token = device.json()["deviceToken"]
    validated = client.post(
        f"/api/v1/devices/{device_id}/license/validate", headers={"X-Device-Token": token}
    )
    assert validated.status_code == 200, validated.text
    body = validated.json()
    assert body["valid"] is True
    assert body["plan"] == "free"
    assert body["offlineGraceHours"] == 72
    assert body["offlineValidUntil"] is not None

    for index in range(3):
        response = client.post(
            "/api/v1/projects", json={"name": f"Proyek {index}"}, headers=_auth(owner["token"])
        )
        assert response.status_code == 201, response.text
    over = client.post(
        "/api/v1/projects", json={"name": "Proyek 4"}, headers=_auth(owner["token"])
    )
    assert over.status_code == 403
    assert "Batas proyek" in over.json()["detail"]

    # Non-member cannot validate another organization's device license.
    stranger = client.post(
        f"/api/v1/devices/{device_id}/license/validate", headers={"X-Device-Token": "salah"}
    )
    assert stranger.status_code == 401

    # Expired trial is not valid and blocks device validation.
    db_session.expire_all()
    license_row = db_session.get(License, created.json()["license"]["id"])
    assert license_row is not None
    license_row.status = "trialing"
    license_row.trial_ends_at = datetime.now(UTC) - timedelta(days=1)
    license_row.expires_at = None
    db_session.commit()
    expired = client.post(
        f"/api/v1/devices/{device_id}/license/validate", headers={"X-Device-Token": token}
    )
    assert expired.status_code == 200
    assert expired.json()["valid"] is False
    assert expired.json()["offlineValidUntil"] is None


def test_admin_overview_users_devices_and_audit_logs(
    client: TestClient, db_session: Session
) -> None:
    owner = _register(client, "audit@studio.test", "Studio Audit")
    org_id = owner["organization"]["id"]
    admin = _make_superadmin(db_session)
    admin_token = _admin_login(client)

    overview = client.get("/api/v1/admin/overview", headers=_auth(admin_token))
    assert overview.status_code == 200, overview.text
    # Registered organization plus the superadmin's "Administrasi" organization.
    assert overview.json()["organizations"] == 2
    assert overview.json()["users"] == 2

    organizations = client.get("/api/v1/admin/organizations", headers=_auth(admin_token))
    assert organizations.status_code == 200
    row = next(item for item in organizations.json() if item["id"] == org_id)
    assert row["licensePlan"] == "pro"
    assert row["licenseStatus"] == "trialing"

    users = client.get("/api/v1/admin/users", headers=_auth(admin_token))
    assert users.status_code == 200
    owner_row = next(item for item in users.json() if item["email"] == "audit@studio.test")

    deactivated = client.patch(
        f"/api/v1/admin/users/{owner_row['id']}",
        json={"isActive": False},
        headers=_auth(admin_token),
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["isActive"] is False
    blocked_login = client.post(
        "/api/v1/auth/login", json={"email": "audit@studio.test", "password": "rahasia123"}
    )
    assert blocked_login.status_code == 401

    self_block = client.patch(
        f"/api/v1/admin/users/{admin.id}", json={"isActive": False}, headers=_auth(admin_token)
    )
    assert self_block.status_code == 400

    audit_logs = client.get("/api/v1/admin/audit-logs", headers=_auth(admin_token))
    assert audit_logs.status_code == 200
    actions = {item["action"] for item in audit_logs.json()}
    assert {"auth.registered", "auth.login", "admin.user.updated"} <= actions

    plans = client.get("/api/v1/licenses/plans")
    assert plans.status_code == 200
    assert {item["plan"] for item in plans.json()} == {
        "free",
        "personal",
        "pro",
        "agency",
        "enterprise",
    }
