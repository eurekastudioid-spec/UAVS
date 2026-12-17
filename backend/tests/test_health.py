"""API shell tests: root info and database-backed health."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.main import app


def test_root_describes_service(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "ULTIMATE AUTO VIDEO STUDIO"
    assert body["health"] == "/api/v1/health"
    assert body["docs"] == "/docs"


def test_openapi_and_docs_are_available(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    spec = client.get("/api/v1/openapi.json")
    assert spec.status_code == 200
    assert "/api/v1/health" in spec.json()["paths"]


def test_health_is_degraded_before_migration(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["connected"] is True
    assert body["database"]["dialect"] == "sqlite"
    assert body["database"]["schema_revision"] is None
    assert "db:upgrade" in body["database"]["message"]


def test_health_ok_with_schema_revision(migrated_client: TestClient) -> None:
    response = migrated_client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.1.0"
    assert body["environment"] == "development"
    assert body["database"] == {
        "connected": True,
        "dialect": "sqlite",
        "schema_revision": "testrev",
        "message": None,
    }
    assert body["timestamp"].endswith("Z") or "+00:00" in body["timestamp"]


def test_health_reports_database_failure() -> None:
    broken_engine = create_engine("sqlite:////proc/satset-does-not-exist/db.sqlite")

    def override_get_db():
        with Session(broken_engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            response = test_client.get("/api/v1/health")
        body = response.json()
        assert response.status_code == 200
        assert body["status"] == "degraded"
        assert body["database"]["connected"] is False
        assert body["database"]["schema_revision"] is None
    finally:
        app.dependency_overrides.clear()
        broken_engine.dispose()


def test_cors_allows_web_dev_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
