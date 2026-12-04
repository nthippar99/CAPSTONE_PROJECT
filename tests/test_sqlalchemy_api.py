from uuid import uuid4

from sqlalchemy import select

from app.db.models import AlertRow, DeviceRow


def test_api_uses_request_scoped_sqlalchemy_repository(client, sqlite_database):
    _, session_factory = sqlite_database
    device_id = uuid4()
    device_data = {
        "device_id": str(device_id),
        "name": "Router",
        "device_type": "router",
        "ip_address": "192.168.1.1",
        "status": "online",
    }

    created = client.post("/devices", json=device_data)
    assert created.status_code == 201
    assert created.json()["device_id"] == str(device_id)

    assert client.get(f"/devices/{device_id}").json() == created.json()
    assert client.post("/devices", json=device_data).status_code == 409
    assert client.post(
        "/devices",
        json={**device_data, "name": ""},
    ).status_code == 422

    assert client.patch(
        f"/devices/{device_id}/status", json={"status": "offline"}
    ).status_code == 200
    assert client.patch(
        f"/devices/{device_id}/status", json={"status": "offline"}
    ).status_code == 200
    alerts = client.get("/alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["device_id"] == str(device_id)

    assert client.get("/devices/summary").json() == {
        "total_devices": 1,
        "online_count": 0,
        "offline_count": 1,
        "device_types": ["router"],
    }
    assert client.get(f"/devices/{device_id}/probe").json() == {
        "device_id": str(device_id),
        "reachable": True,
        "simulated": True,
    }
    assert client.get(f"/devices/{uuid4()}").status_code == 404

    with session_factory() as session:
        device = session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        persisted_alerts = session.scalars(select(AlertRow)).all()

    assert device is not None
    assert device.status == "offline"
    assert len(persisted_alerts) == 1
    assert persisted_alerts[0].device_id == device_id