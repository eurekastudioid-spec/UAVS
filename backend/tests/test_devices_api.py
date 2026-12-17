"""Hybrid worker device API tests (PHASE 8)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_device_registration_heartbeat_and_command_queue(client: TestClient) -> None:
    registered = client.post(
        "/api/v1/devices/register",
        json={"name": "Desktop Agent", "fingerprint": "fp-1", "platform": "windows"},
    )
    assert registered.status_code == 201, registered.text
    payload = registered.json()
    device_id = payload["device"]["id"]
    token = payload["deviceToken"]
    assert payload["device"]["status"] == "active"

    listed = client.get("/api/v1/devices")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    heartbeat = client.post(
        f"/api/v1/devices/{device_id}/heartbeat",
        headers={"X-Device-Token": token},
        json={"appVersion": "1.0.0"},
    )
    assert heartbeat.status_code == 200
    assert heartbeat.json()["appVersion"] == "1.0.0"
    assert heartbeat.json()["lastSeenAt"] is not None

    unauthorized = client.post(
        f"/api/v1/devices/{device_id}/heartbeat",
        headers={"X-Device-Token": "salah"},
        json={},
    )
    assert unauthorized.status_code == 401

    command = client.post(
        f"/api/v1/devices/{device_id}/commands",
        json={"commandType": "render", "payload": {"jobId": "job-1"}},
    )
    assert command.status_code == 201, command.text
    command_id = command.json()["id"]
    assert command.json()["status"] == "pending"

    polled = client.get(
        f"/api/v1/devices/{device_id}/commands",
        headers={"X-Device-Token": token},
        params={"status": "pending"},
    )
    assert polled.status_code == 200
    assert [item["id"] for item in polled.json()] == [command_id]

    result = client.post(
        f"/api/v1/devices/{device_id}/commands/{command_id}/result",
        headers={"X-Device-Token": token},
        json={"status": "succeeded", "progress": 100, "result": {"output": "ok"}},
    )
    assert result.status_code == 200
    assert result.json()["status"] == "succeeded"
    assert result.json()["progress"] == 100

    revoked = client.delete(f"/api/v1/devices/{device_id}")
    assert revoked.status_code == 204
    gone = client.get(f"/api/v1/devices/{device_id}")
    assert gone.status_code == 200
    assert gone.json()["status"] == "revoked"
