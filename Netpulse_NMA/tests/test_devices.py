import io
import json
import logging
import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.models import AlertResponse, DeviceCreate, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DEFAULT_PAGE_SIZE,
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def application_log_stream(client):
    handler = logging.getLogger("app").handlers[0]
    original_stream = handler.stream
    stream = io.StringIO()
    handler.setStream(stream)
    try:
        yield stream
    finally:
        handler.setStream(original_stream)


def assert_request_completed_event(output, request_id):
    events = [json.loads(line) for line in output.splitlines()]
    completed = [event for event in events if event["event"] == "request_completed"]
    assert len(completed) == 1
    event = completed[0]
    assert event["level"] == "info"
    assert datetime.fromisoformat(event["timestamp"]).tzinfo is not None
    assert event["request_id"] == request_id
    return event


def test_device_lifecycle(client, application_log_stream):
    request_id = "lab-trace_201"
    response = client.post("/devices", json={
        "name": "Router", "device_type": "router", "ip_address": "192.168.1.1"
    }, headers={"X-Request-ID": request_id})
    assert response.status_code == 201
    assert response.headers["X-Request-ID"] == request_id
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
    events = [json.loads(line) for line in application_log_stream.getvalue().splitlines()]
    business_events = [event for event in events if event["event"] != "request_completed"]
    assert [event["event"] for event in business_events] == [
        "device_registration_requested", "device_registered",
        "offline_alert_created", "device_status_changed", "device_deleted",
        "domain_error",
    ]
    assert [event["level"] for event in business_events] == [
        "info", "info", "info", "info", "info", "warning"
    ]
    assert all(event["device_id"] == device["device_id"] for event in business_events)
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", event["request_id"]) for event in events)
    completed_events = [event for event in events if event["event"] == "request_completed"]
    assert len(completed_events) == 7
    assert all(event["request_id"] for event in completed_events)
    assert all(event["duration_ms"] >= 0 for event in completed_events)
    assert business_events[0]["request_id"] == request_id


def test_list_devices_filters_sorts_and_paginates(client):
    devices = [
        {
            "device_id": str(UUID(int=3)),
            "name": "Branch Router",
            "device_type": "router",
            "ip_address": "192.168.10.3",
            "status": "online",
        },
        {
            "device_id": str(UUID(int=1)),
            "name": "Floor Switch",
            "device_type": "switch",
            "ip_address": "192.168.10.1",
            "status": "offline",
        },
        {
            "device_id": str(UUID(int=2)),
            "name": "Branch Server",
            "device_type": "server",
            "ip_address": "192.168.10.2",
            "status": "online",
        },
    ]
    for device in devices:
        assert client.post("/devices", json=device).status_code == 201

    ordered_ids = [device["device_id"] for device in sorted(
        devices, key=lambda device: device["device_id"]
    )]
    response = client.get("/devices", headers={"X-Request-ID": "lab-list-401"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "lab-list-401"
    assert [device["device_id"] for device in response.json()] == ordered_ids
    assert [device["device_id"] for device in client.get(
        "/devices", params={"status": "online"}
    ).json()] == ordered_ids[1:]
    assert [device["device_id"] for device in client.get(
        "/devices", params={"device_type": "switch"}
    ).json()] == ordered_ids[:1]
    assert [device["device_id"] for device in client.get(
        "/devices", params={"search": "BRANCH"}
    ).json()] == ordered_ids[1:]
    assert [device["device_id"] for device in client.get(
        "/devices",
        params={"status": "online", "device_type": "router", "search": "branch"},
    ).json()] == ordered_ids[2:]
    assert [device["device_id"] for device in client.get(
        "/devices", params={"limit": 1, "offset": 1}
    ).json()] == ordered_ids[1:2]

    for device_id in range(4, DEFAULT_PAGE_SIZE + 3):
        assert client.post(
            "/devices",
            json={
                "device_id": str(UUID(int=device_id)),
                "name": f"Paging Device {device_id}",
                "device_type": "router",
                "ip_address": f"198.51.100.{device_id}",
                "status": "online",
            },
        ).status_code == 201

    all_devices = client.get("/devices").json()
    offset_page = client.get("/devices", params={"offset": 1}).json()
    assert len(all_devices) == DEFAULT_PAGE_SIZE + 2
    assert [device["device_id"] for device in all_devices] == sorted(ordered_ids + [
        str(UUID(int=device_id))
        for device_id in range(4, DEFAULT_PAGE_SIZE + 3)
    ])
    assert len(offset_page) == DEFAULT_PAGE_SIZE
    assert [device["device_id"] for device in offset_page] == [
        device["device_id"] for device in all_devices[1 : DEFAULT_PAGE_SIZE + 1]
    ]


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_list_devices_rejects_invalid_pagination(client, query):
    response = client.get(f"/devices?{query}")

    assert response.status_code == 422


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


def test_unknown_device_logs_warning_without_changing_response(
    client, application_log_stream
):
    device_id = uuid4()
    request_id = "lab-trace_201"

    response = client.get(
        f"/devices/{device_id}", headers={"X-Request-ID": request_id}
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Device not found"}
    assert response.headers["X-Request-ID"] == request_id
    events = [json.loads(line) for line in application_log_stream.getvalue().splitlines()]
    warnings = [event for event in events if event["level"] == "warning"]
    assert len(warnings) == 1
    assert warnings[0] == {
        "event": "domain_error",
        "level": "warning",
        "timestamp": warnings[0]["timestamp"],
        "device_id": str(device_id),
        "request_id": request_id,
        "error_type": "DeviceNotFoundError",
    }
    completed = [event for event in events if event["event"] == "request_completed"]
    assert len(completed) == 1
    assert completed[0]["status_code"] == 404
    assert completed[0]["path"] == "/devices/{device_id}"


@pytest.mark.parametrize("request_id", ["unsafe value", "x" * 65, "unsafe/value"])
def test_unsafe_request_id_is_replaced(client, application_log_stream, request_id):
    response = client.get("/health", headers={"X-Request-ID": request_id})

    assert response.status_code == 200
    generated_id = response.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", generated_id)
    assert_request_completed_event(application_log_stream.getvalue(), generated_id)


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


def test_duplicate_registration_returns_conflict(client, application_log_stream):
    device_id = uuid4()
    data = {"device_id": str(device_id), "name": "Router", "device_type": "router", "ip_address": "192.168.1.1"}
    assert client.post("/devices", json=data).status_code == 201
    response = client.post("/devices", json=data)
    assert response.status_code == 409
    assert response.json() == {"detail": "Device already exists"}
    events = [json.loads(line) for line in application_log_stream.getvalue().splitlines()]
    warnings = [event for event in events if event["level"] == "warning"]
    assert len(warnings) == 1
    assert warnings[0]["error_type"] == "DeviceAlreadyExistsError"
    assert warnings[0]["device_id"] == str(device_id)


def test_request_completed_uses_path_without_query(client, application_log_stream):
    request_id = "lab-trace_201"
    response = client.get(
        "/health?access_token=private-value",
        headers={"X-Request-ID": request_id},
    )

    assert response.status_code == 200
    event = assert_request_completed_event(
        application_log_stream.getvalue(), request_id
    )
    assert event["method"] == "GET"
    assert event["path"] == "/health"
    assert event["status_code"] == 200
    assert event["duration_ms"] >= 0
    assert "private-value" not in application_log_stream.getvalue()


def test_generated_request_id_is_logged(client, application_log_stream):
    response = client.get("/health")

    assert response.status_code == 200
    request_id = response.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f]{32}", request_id)
    assert_request_completed_event(application_log_stream.getvalue(), request_id)


def test_unexpected_exception_logs_safe_stack_and_completes_once(
    client, application_log_stream, monkeypatch
):
    def fail_summary(service):
        raise RuntimeError("credential=private-value")

    monkeypatch.setattr(DeviceService, "get_device_summary", fail_summary)
    request_id = "lab-error-401"
    with TestClient(app, raise_server_exceptions=False) as error_client:
        response = error_client.get(
            "/devices/summary?token=query-private-value",
            headers={"X-Request-ID": request_id, "Authorization": client.headers["Authorization"]},
        )

    output = application_log_stream.getvalue()
    events = [json.loads(line) for line in output.splitlines()]
    errors = [event for event in events if event["event"] == "request_failed"]
    completed = [event for event in events if event["event"] == "request_completed"]
    assert len(errors) == 1
    assert len(completed) == 1
    assert errors[0]["level"] == "error"
    assert errors[0]["exception_type"] == "RuntimeError"
    assert errors[0]["stack_trace"]
    assert completed[0]["status_code"] == 500
    assert errors[0]["request_id"] == request_id
    assert completed[0]["request_id"] == request_id
    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == request_id
    assert response.text == "Internal Server Error"
    assert "private-value" not in output
    assert "query-private-value" not in output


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