import logging
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import app.db.database as database
import app.main as main
from app.main import app
from app.models import AlertResponse, DeviceCreate, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes.devices import get_device_service
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError, DeviceService


@pytest.fixture
def client(sqlite_database, monkeypatch):
    engine, session_factory = sqlite_database
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    monkeypatch.setattr(main, "engine", engine)
    service = DeviceService(InMemoryDeviceRepository())
    app.dependency_overrides[get_device_service] = lambda: service
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_device_lifecycle(client, caplog):
    caplog.set_level(logging.INFO, logger="app.events")
    response = client.post("/devices", json={
        "name": "Router", "device_type": "router", "ip_address": "192.168.1.1"
    })
    assert response.status_code == 201
    device = response.json()
    assert str(UUID(device["device_id"])) == device["device_id"]
    assert device["name"] == "Router"
    assert device["status"] == "online"
    assert device["device_type"] == "router"
    assert device["ip_address"] == "192.168.1.1"
    device_url = f"/devices/{device['device_id']}"

    assert client.get("/devices").json() == [device]
    assert client.get(device_url).json() == device
    response = client.put(device_url, json={
        "name": "Switch", "device_type": "switch", "ip_address": "192.168.1.2",
        "status": "offline"
    })
    assert response.status_code == 200
    assert response.json()["status"] == "offline"
    assert response.json()["device_id"] == device["device_id"]
    assert client.delete(device_url).status_code == 204
    assert client.get(device_url).status_code == 404
    assert client.get("/devices").json() == []
    assert [record.message.split()[0] for record in caplog.records] == [
        "device.created", "device.updated", "device.deleted"
    ]


def test_invalid_and_missing_devices(client):
    valid = {"name": "Router", "device_type": "router", "ip_address": "192.168.1.1"}
    for invalid in [
        {"name": ""}, {"status": "unknown"}, {"device_type": "unknown"},
        {"ip_address": "256.1.1.1"}, {"ip_address": "::1"},
    ]:
        assert client.post("/devices", json={**valid, **invalid}).status_code == 422
    device_url = f"/devices/{uuid4()}"
    response = client.get(device_url)
    assert response.status_code == 404
    assert response.json() == {"detail": "Device not found"}
    assert client.put(device_url, json=valid).status_code == 404
    assert client.delete(device_url).status_code == 404


def test_status_update_and_alert_models():
    assert StatusUpdate(status="offline").status == "offline"
    with pytest.raises(ValidationError):
        StatusUpdate(status="unknown")
    device_id = uuid4()
    timestamp = datetime.now(timezone.utc)
    alert = AlertResponse(device_id=device_id, message="Device offline", timestamp=timestamp)
    assert alert.model_dump() == {
        "device_id": device_id, "message": "Device offline", "timestamp": timestamp
    }


def test_repository_isolation_and_defensive_copies():
    repository = InMemoryDeviceRepository()
    other_repository = InMemoryDeviceRepository()
    data = DeviceCreate(name="Router", device_type="router", ip_address="192.168.1.1")
    device = repository.add_device(data)
    device_id = device.device_id
    device.name = "Changed"
    data.name = "Changed input"
    assert repository.get_device(device_id).name == "Router"

    listed = repository.list_devices()
    listed[0].name = "Changed list item"
    listed.clear()
    fetched = repository.get_device(device_id)
    fetched.name = "Changed fetched item"
    assert repository.get_device(device_id).name == "Router"

    updated = repository.update_status(device_id, "offline")
    assert updated.status == "offline"
    updated.status = "online"
    assert repository.get_device(device_id).status == "offline"
    assert repository.update_status(uuid4(), "offline") is None

    alert = AlertResponse(device_id=device_id, message="Device offline", timestamp=datetime.now(timezone.utc))
    saved = repository.save_alert(alert)
    alert.message = "Changed input"
    saved.message = "Changed result"
    alerts = repository.list_alerts()
    assert alerts[0].message == "Device offline"
    alerts[0].message = "Changed list item"
    alerts.clear()
    assert repository.list_alerts()[0].message == "Device offline"
    assert other_repository.list_devices() == []
    assert other_repository.list_alerts() == []


def test_service_registration_and_missing_devices():
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)
    data = DeviceCreate(name="Router", device_type="router", ip_address="192.168.1.1")
    assert service.register(data).device_id == data.device_id
    assert service.list() == [service.get(data.device_id)]
    with pytest.raises(DeviceAlreadyExistsError):
        service.register(data)
    assert len(service.list()) == 1
    missing_id = uuid4()
    with pytest.raises(DeviceNotFoundError):
        service.get(missing_id)
    with pytest.raises(DeviceNotFoundError):
        service.update_status(missing_id, "offline")


def test_offline_transition_only_fires_after_stored_change(monkeypatch):
    repository = InMemoryDeviceRepository()
    service = DeviceService(repository)
    calls = []

    def record_alert(repo, device_id):
        calls.append((repo, device_id, repo.get_device(device_id).status))

    monkeypatch.setattr("app.services.device_service.create_offline_alert", record_alert)
    offline = service.register(DeviceCreate(
        name="Offline", device_type="server", ip_address="192.168.1.2", status="offline"
    ))
    service.update_status(offline.device_id, "offline")
    assert calls == []
    service.update_status(offline.device_id, "online")
    service.update_status(offline.device_id, "offline")
    service.update_status(offline.device_id, "offline")
    assert calls == [(repository, offline.device_id, "offline")]

    online = service.register(DeviceCreate(
        name="Online", device_type="router", ip_address="192.168.1.1"
    ))
    service.update_device(online.device_id, DeviceCreate(
        name="Online", device_type="router", ip_address="192.168.1.1", status="offline"
    ))
    assert calls[-1] == (repository, online.device_id, "offline")
    assert len(calls) == 2


def test_duplicate_registration_returns_conflict(client):
    data = {"device_id": str(uuid4()), "name": "Router", "device_type": "router", "ip_address": "192.168.1.1"}
    assert client.post("/devices", json=data).status_code == 201
    response = client.post("/devices", json=data)
    assert response.status_code == 409
    assert response.json() == {"detail": "Device already exists"}


def test_http_status_update(client):
    data = {"name": "Router", "device_type": "router", "ip_address": "192.168.1.1"}
    device = client.post("/devices", json=data).json()
    url = f"/devices/{device['device_id']}/status"
    response = client.patch(url, json={"status": "offline"})
    assert response.status_code == 200
    assert response.json()["status"] == "offline"
    assert client.get(f"/devices/{device['device_id']}").json()["status"] == "offline"
    assert client.patch(url, json={"status": "invalid"}).status_code == 422
    assert client.patch(f"/devices/{uuid4()}/status", json={"status": "online"}).status_code == 404


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_device_summary_endpoint(client):
    response = client.get("/devices/summary")

    assert response.status_code == 200
    assert response.json() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "device_types": [],
    }


def test_simulated_device_probe_does_not_change_device_or_alerts(client):
    response = client.post("/devices", json={
        "name": "Router", "device_type": "router", "ip_address": "192.168.1.1"
    })
    device_id = response.json()["device_id"]

    probe_response = client.get(f"/devices/{device_id}/probe")

    assert probe_response.status_code == 200
    assert probe_response.json() == {
        "device_id": device_id,
        "reachable": True,
        "simulated": True,
    }
    assert client.get(f"/devices/{device_id}").json()["status"] == "online"
    assert client.get("/alerts").json() == []


def test_probe_missing_device_returns_not_found(client):
    response = client.get(f"/devices/{uuid4()}/probe")

    assert response.status_code == 404
    assert response.json() == {"detail": "Device not found"}


def test_openapi_examples_and_responses(client):
    schema = client.get("/openapi.json").json()
    models = schema["components"]["schemas"]
    device_example = models["DeviceCreate"]["examples"][0]
    status_example = models["StatusUpdate"]["examples"][0]
    assert DeviceCreate.model_validate(device_example).status == "online"
    assert StatusUpdate.model_validate(status_example).status == "offline"
    assert set(models["DeviceCreate"]["properties"]) == {
        "device_id", "name", "device_type", "ip_address", "status"
    }
    assert models["DeviceCreate"]["properties"]["device_id"]["description"] == (
        "UUID identifier; omit to generate one automatically."
    )
    assert set(models["StatusUpdate"]["properties"]) == {"status"}

    paths = schema["paths"]
    assert {"201", "409"} <= paths["/devices"]["post"]["responses"].keys()
    for method, success in (("get", "200"), ("put", "200"), ("delete", "204")):
        assert {success, "404"} <= paths["/devices/{device_id}"][method]["responses"].keys()
    assert {"200", "404"} <= paths["/devices/{device_id}/status"]["patch"]["responses"].keys()


def test_offline_alerts_are_created_only_for_transitions(client):
    data = {"name": "Router", "device_type": "router", "ip_address": "192.168.1.1"}
    offline = client.post("/devices", json={**data, "status": "offline"}).json()
    offline_url = f"/devices/{offline['device_id']}/status"
    assert client.patch(offline_url, json={"status": "offline"}).status_code == 200
    assert client.get("/alerts").json() == []

    online = client.post("/devices", json=data).json()
    url = f"/devices/{online['device_id']}/status"
    before = datetime.now(timezone.utc)
    assert client.patch(url, json={"status": "offline"}).status_code == 200
    assert client.patch(url, json={"status": "offline"}).status_code == 200
    after = datetime.now(timezone.utc)
    alerts = client.get("/alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["device_id"] == online["device_id"]
    assert "offline" in alerts[0]["message"]
    timestamp = datetime.fromisoformat(alerts[0]["timestamp"].replace("Z", "+00:00"))
    assert timestamp.utcoffset() == timezone.utc.utcoffset(timestamp)
    assert before <= timestamp <= after

    assert client.patch(url, json={"status": "online"}).status_code == 200
    assert client.patch(url, json={"status": "offline"}).status_code == 200
    assert len(client.get("/alerts").json()) == 2
    assert client.patch(f"/devices/{uuid4()}/status", json={"status": "offline"}).status_code == 404
    assert len(client.get("/alerts").json()) == 2