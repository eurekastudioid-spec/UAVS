"""Project Manager API tests: CRUD, versioned config, history, export/import, presets, isolation."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Organization


def _config_payload(name: str = "Proyek A", **overrides: object) -> dict:
    config: dict = {
        "schemaVersion": 1,
        "name": name,
        "folders": {"visual": "", "audio": "", "output": ""},
        "render": {
            "resolution": "1080p",
            "fps": 30,
            "videoCodec": "h264",
            "audioCodec": "aac",
            "encoder": "auto",
            "rateControl": "vbr",
            "bitrateKbps": 10000,
            "audioBitrateKbps": 192,
        },
        "playlist": {
            "mode": "L1",
            "shuffle": False,
            "pinTopThree": False,
            "allowDuplicates": False,
            "targetDurationSeconds": None,
            "randomSeed": None,
        },
    }
    config.update(overrides)
    return config


def _create_project(client: TestClient, name: str = "Proyek A", **extra: object) -> dict:
    response = client.post("/api/v1/projects", json={"name": name, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def test_local_workspace_bootstrap_and_data_isolation(client: TestClient, db_session: Session) -> None:
    first = client.get("/api/v1/projects")
    assert first.status_code == 200
    assert first.json() == {"items": [], "total": 0}

    organizations = db_session.scalars(select(Organization)).all()
    assert len(organizations) == 1
    local_org = organizations[0]
    assert local_org.slug == "local"

    # A second request must reuse the same workspace instead of creating another one.
    client.get("/api/v1/projects")
    db_session.expire_all()
    assert len(db_session.scalars(select(Organization)).all()) == 1

    other_org = Organization(name="Studio Lain", slug="studio-lain", plan="pro")
    db_session.add(other_org)
    db_session.commit()
    other_headers = {"X-Organization-Id": other_org.id}

    project = _create_project(client, "Proyek Lokal")
    assert client.get("/api/v1/projects", headers=other_headers).json()["total"] == 0
    for method, path in (
        ("get", f"/api/v1/projects/{project['id']}"),
        ("delete", f"/api/v1/projects/{project['id']}"),
        ("get", f"/api/v1/projects/{project['id']}/configs"),
        ("get", f"/api/v1/projects/{project['id']}/export"),
        ("post", f"/api/v1/projects/{project['id']}/duplicate"),
        ("get", f"/api/v1/projects/{project['id']}/assets"),
    ):
        response = getattr(client, method)(path, headers=other_headers)
        assert response.status_code == 404, f"{method.upper()} {path} should be hidden from other org"

    other_project = client.post(
        "/api/v1/projects", json={"name": "Proyek Lain"}, headers=other_headers
    )
    assert other_project.status_code == 201
    local_list = client.get("/api/v1/projects").json()
    assert [item["name"] for item in local_list["items"]] == ["Proyek Lokal"]

    unknown = client.get("/api/v1/projects", headers={"X-Organization-Id": "tidak-ada"})
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "Organisasi tidak ditemukan."


def test_project_crud_config_versions_history_and_restore(
    client: TestClient, db_session: Session
) -> None:
    created = _create_project(
        client, "Lagu Kenangan", description="  Proyek pertama  ", config=_config_payload("Diabaikan")
    )
    project_id = created["id"]
    assert created["name"] == "Lagu Kenangan"
    assert created["description"] == "Proyek pertama"
    assert created["status"] == "draft"
    assert created["currentConfigVersion"] == 1
    assert created["config"]["name"] == "Lagu Kenangan"
    assert created["config"]["render"]["resolution"] == "1080p"
    assert created["counts"] == {
        "audioAssetCount": 0,
        "visualAssetCount": 0,
        "invalidAssetCount": 0,
    }

    listed = client.get("/api/v1/projects").json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == project_id

    patched = client.patch(
        f"/api/v1/projects/{project_id}", json={"description": "Baru", "status": "active"}
    )
    assert patched.status_code == 200
    assert patched.json()["description"] == "Baru"
    assert patched.json()["status"] == "active"
    assert patched.json()["currentConfigVersion"] == 1

    # Saving a changed configuration creates version 2.
    changed = _config_payload("Lagu Kenangan")
    changed["render"].update({"resolution": "2160p", "fps": 60, "videoCodec": "h265", "bitrateKbps": 45000})
    changed["playlist"].update({"mode": "L2", "shuffle": True, "targetDurationSeconds": 3600})
    saved = client.put(f"/api/v1/projects/{project_id}/config", json=changed)
    assert saved.status_code == 200, saved.text
    assert saved.json()["currentConfigVersion"] == 2
    assert saved.json()["config"]["render"]["fps"] == 60
    assert saved.json()["config"]["playlist"]["targetDurationSeconds"] == 3600

    # Saving identical content does not add noise to the history.
    again = client.put(f"/api/v1/projects/{project_id}/config", json=changed)
    assert again.status_code == 200
    assert again.json()["currentConfigVersion"] == 2

    history = client.get(f"/api/v1/projects/{project_id}/configs").json()
    assert [item["version"] for item in history["items"]] == [2, 1]
    assert history["items"][0]["isCurrent"] is True
    assert history["items"][0]["resolution"] == "2160p"
    assert history["items"][1]["isCurrent"] is False
    assert history["items"][1]["resolution"] == "1080p"
    assert history["items"][1]["mode"] == "L1"

    version_one = client.get(f"/api/v1/projects/{project_id}/configs/1")
    assert version_one.status_code == 200
    assert version_one.json()["config"]["render"]["resolution"] == "1080p"
    assert client.get(f"/api/v1/projects/{project_id}/configs/99").status_code == 404

    # Restoring version 1 appends version 3 with the old content; history is kept.
    restored = client.post(f"/api/v1/projects/{project_id}/configs/1/restore")
    assert restored.status_code == 200
    assert restored.json()["currentConfigVersion"] == 3
    assert restored.json()["config"]["render"]["resolution"] == "1080p"
    assert restored.json()["config"]["playlist"]["mode"] == "L1"
    versions = [item["version"] for item in client.get(f"/api/v1/projects/{project_id}/configs").json()["items"]]
    assert versions == [3, 2, 1]

    # Renaming through PATCH also archives a configuration version with the new name.
    renamed = client.patch(f"/api/v1/projects/{project_id}", json={"name": "Lagu Baru"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Lagu Baru"
    assert renamed.json()["config"]["name"] == "Lagu Baru"
    assert renamed.json()["currentConfigVersion"] == 4

    logs = db_session.scalars(select(AuditLog).order_by(AuditLog.created_at)).all()
    actions = {log.action for log in logs}
    assert {
        "workspace.bootstrap",
        "project.created",
        "project.updated",
        "project.config.saved",
        "project.config.restored",
    } <= actions

    deleted = client.delete(f"/api/v1/projects/{project_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/projects/{project_id}").status_code == 404
    assert client.get("/api/v1/projects").json()["total"] == 0
    db_session.expire_all()
    # Audit logs survive project deletion (the FK is SET NULL, not CASCADE).
    kept = db_session.scalars(select(AuditLog).where(AuditLog.entity_id == project_id)).all()
    assert any(log.action == "project.deleted" for log in kept)


def test_config_validation_rejects_invalid_payloads(client: TestClient) -> None:
    project = _create_project(client)
    url = f"/api/v1/projects/{project['id']}/config"

    bad_fps = _config_payload()
    bad_fps["render"]["fps"] = 120
    assert client.put(url, json=bad_fps).status_code == 422

    bad_bitrate = _config_payload()
    bad_bitrate["render"]["bitrateKbps"] = 100
    assert client.put(url, json=bad_bitrate).status_code == 422

    bad_version = _config_payload(schemaVersion=2)
    assert client.put(url, json=bad_version).status_code == 422

    extra_field = _config_payload()
    extra_field["unknownField"] = True
    assert client.put(url, json=extra_field).status_code == 422

    bad_mode = _config_payload()
    bad_mode["playlist"]["mode"] = "L9"
    assert client.put(url, json=bad_mode).status_code == 422

    blank_name = _config_payload(name="   ")
    assert client.put(url, json=blank_name).status_code == 422

    assert client.patch(f"/api/v1/projects/{project['id']}", json={"name": "  "}).status_code == 422
    # None of the rejected requests created a version.
    assert client.get(f"/api/v1/projects/{project['id']}").json()["currentConfigVersion"] == 1


def test_duplicate_export_and_import_roundtrip(client: TestClient) -> None:
    full_config = _config_payload("Sumber")
    full_config["folders"] = {"visual": "D:/bahan/visual", "audio": "D:/bahan/audio", "output": "D:/hasil"}
    full_config["render"].update({"resolution": "1440p", "fps": 50, "encoder": "nvenc", "rateControl": "cbr"})
    full_config["playlist"].update({"mode": "L4", "randomSeed": 42})
    original = _create_project(client, "Sumber", description="Untuk ekspor", config=full_config)
    original_id = original["id"]

    copy = client.post(f"/api/v1/projects/{original_id}/duplicate")
    assert copy.status_code == 201
    copied = copy.json()
    assert copied["id"] != original_id
    assert copied["name"] == "Sumber (Salinan)"
    assert copied["currentConfigVersion"] == 1
    assert copied["config"]["render"] == original["config"]["render"]
    assert copied["config"]["playlist"] == original["config"]["playlist"]
    assert copied["config"]["name"] == "Sumber (Salinan)"
    assert copied["description"] == "Untuk ekspor"

    exported = client.get(f"/api/v1/projects/{original_id}/export")
    assert exported.status_code == 200
    document = exported.json()
    assert document["format"] == "satset-studio.project"
    assert document["formatVersion"] == 1
    assert document["project"]["name"] == "Sumber"
    assert document["project"]["description"] == "Untuk ekspor"
    assert document["project"]["config"]["folders"]["output"] == "D:/hasil"
    assert document["exportedAt"]

    assert client.delete(f"/api/v1/projects/{original_id}").status_code == 204

    imported = client.post("/api/v1/projects/import", json=document)
    assert imported.status_code == 201, imported.text
    restored = imported.json()
    assert restored["id"] != original_id
    assert restored["name"] == "Sumber"
    assert restored["description"] == "Untuk ekspor"
    assert restored["config"] == document["project"]["config"]

    # Importing the same document again keeps names distinct and reports the rename in config.
    second = client.post("/api/v1/projects/import", json=document)
    assert second.status_code == 201
    assert second.json()["name"] == "Sumber (impor)"
    assert second.json()["config"]["name"] == "Sumber (impor)"

    wrong_format = {**document, "format": "lain"}
    assert client.post("/api/v1/projects/import", json=wrong_format).status_code == 422
    wrong_version = {**document, "formatVersion": 2}
    assert client.post("/api/v1/projects/import", json=wrong_version).status_code == 422
    bad_config = {**document, "project": {**document["project"], "config": _config_payload(name="X", schemaVersion=9)}}
    assert client.post("/api/v1/projects/import", json=bad_config).status_code == 422


def test_presets_builtin_create_delete_and_isolation(
    client: TestClient, db_session: Session
) -> None:
    listed = client.get("/api/v1/presets")
    assert listed.status_code == 200
    presets = listed.json()["items"]
    assert [preset["name"] for preset in presets] == [
        "YouTube 1080p 30fps",
        "YouTube 1080p 60fps",
        "YouTube 4K 60fps H.265",
    ]
    assert all(preset["isBuiltin"] for preset in presets)
    four_k = next(preset for preset in presets if preset["name"] == "YouTube 4K 60fps H.265")
    assert four_k["config"]["render"]["resolution"] == "2160p"
    assert four_k["config"]["render"]["fps"] == 60
    assert "folders" not in four_k["config"]

    # A second request must not duplicate the built-in presets.
    assert client.get("/api/v1/presets").json()["total"] == 3

    payload = {
        "name": "Gaya Saya",
        "config": {
            "render": _config_payload()["render"] | {"fps": 25, "resolution": "720p", "bitrateKbps": 4000},
            "playlist": _config_payload()["playlist"] | {"mode": "L3", "pinTopThree": True},
        },
    }
    created = client.post("/api/v1/presets", json=payload)
    assert created.status_code == 201, created.text
    custom = created.json()
    assert custom["isBuiltin"] is False
    assert custom["config"]["render"]["fps"] == 25
    assert custom["config"]["playlist"]["mode"] == "L3"
    assert client.get("/api/v1/presets").json()["total"] == 4

    duplicate = client.post("/api/v1/presets", json=payload)
    assert duplicate.status_code == 409
    assert "sudah ada" in duplicate.json()["detail"]

    bad_preset = {**payload, "name": "Rusak", "config": {**payload["config"], "render": {"fps": 12}}}
    assert client.post("/api/v1/presets", json=bad_preset).status_code == 422

    builtin_id = presets[0]["id"]
    assert client.delete(f"/api/v1/presets/{builtin_id}").status_code == 403
    assert client.delete(f"/api/v1/presets/{custom['id']}").status_code == 204
    assert client.delete(f"/api/v1/presets/{custom['id']}").status_code == 404
    assert client.get("/api/v1/presets").json()["total"] == 3

    other_org = Organization(name="Organisasi Lain", slug="organisasi-lain", plan="pro")
    db_session.add(other_org)
    db_session.commit()
    headers = {"X-Organization-Id": other_org.id}
    # The explicit organization starts empty and cannot see or delete local presets.
    assert client.get("/api/v1/presets", headers=headers).json()["total"] == 0
    assert client.delete(f"/api/v1/presets/{builtin_id}", headers=headers).status_code == 404
    other_created = client.post("/api/v1/presets", json=payload, headers=headers)
    assert other_created.status_code == 201
    assert client.get("/api/v1/presets", headers=headers).json()["total"] == 1
    assert client.get("/api/v1/presets").json()["total"] == 3


def test_search_and_status_filter(client: TestClient) -> None:
    alpha = _create_project(client, "Alpha Lagu")
    _create_project(client, "Beta Lagu")
    beta_id = client.get("/api/v1/projects?q=beta").json()["items"][0]["id"]
    assert client.patch(f"/api/v1/projects/{beta_id}", json={"status": "active"}).status_code == 200

    assert [item["name"] for item in client.get("/api/v1/projects?q=alpha").json()["items"]] == [
        "Alpha Lagu"
    ]
    assert client.get("/api/v1/projects?q=tidak-ada").json()["total"] == 0
    assert [item["id"] for item in client.get("/api/v1/projects?status=active").json()["items"]] == [
        beta_id
    ]
    assert client.get("/api/v1/projects?status=draft").json()["items"][0]["id"] == alpha["id"]
    assert client.get("/api/v1/projects?status=aneh").status_code == 422


def test_openapi_lists_phase_1_endpoints(client: TestClient) -> None:
    spec = client.get("/api/v1/openapi.json").json()
    paths = spec["paths"]
    assert "/api/v1/projects" in paths
    assert "/api/v1/projects/{project_id}/config" in paths
    assert "/api/v1/projects/{project_id}/configs" in paths
    assert "/api/v1/projects/{project_id}/export" in paths
    assert "/api/v1/projects/import" in paths
    assert "/api/v1/projects/{project_id}/scan" in paths
    assert "/api/v1/presets" in paths
