from uuid import uuid4

import pytest

from app.models import DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError, DeviceService


@pytest.fixture
def service():
    return DeviceService(InMemoryDeviceRepository())


@pytest.fixture
def device_data():
    return DeviceCreate(name="Router", device_type="router", ip_address="192.168.1.1")


def test_register_device(service, device_data):
    device = service.register(device_data)

    assert device.device_id == device_data.device_id
    assert device.name == device_data.name
    assert device.status == "online"
    assert service.get(device.device_id) == device
    assert service.get_device(device.device_id) == device
    assert service.list() == [device]


def test_empty_device_summary(service):
    assert service.get_device_summary().model_dump() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "device_types": [],
    }


def test_populated_device_summary(service):
    for name, device_type, status, ip_address in [
        ("Router 1", "router", "online", "192.168.1.1"),
        ("Server", "server", "offline", "192.168.1.2"),
        ("Router 2", "router", "offline", "192.168.1.3"),
    ]:
        service.register(DeviceCreate(
            name=name,
            device_type=device_type,
            status=status,
            ip_address=ip_address,
        ))

    assert service.get_device_summary().model_dump() == {
        "total_devices": 3,
        "online_count": 1,
        "offline_count": 2,
        "device_types": ["router", "server"],
    }


def test_register_duplicate_device(service, device_data):
    service.register(device_data)

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(device_data)

    assert len(service.list()) == 1


@pytest.mark.parametrize(
    "operation", ["get", "get_device", "update_status", "update_device", "delete_device"]
)
def test_missing_device(service, device_data, operation):
    device_id = uuid4()
    arguments = {
        "get": (device_id,),
        "get_device": (device_id,),
        "update_status": (device_id, "offline"),
        "update_device": (device_id, device_data),
        "delete_device": (device_id,),
    }

    with pytest.raises(DeviceNotFoundError):
        getattr(service, operation)(*arguments[operation])

    assert service.list_alerts() == []


def test_register_offline_device_has_no_alert(service, device_data):
    device_data.status = "offline"
    device = service.register(device_data)

    assert device.status == "offline"
    assert service.list_alerts() == []


@pytest.mark.parametrize("operation", ["update_status", "update_device"])
def test_offline_transition_creates_one_alert(service, device_data, operation):
    device = service.register(device_data)

    def update_offline():
        if operation == "update_status":
            return service.update_status(device.device_id, "offline")
        return service.update_device(device.device_id, device_data.model_copy(update={"status": "offline"}))

    assert update_offline().status == "offline"
    alerts = service.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == device.device_id
    assert "offline" in alerts[0].message

    assert update_offline().status == "offline"
    assert service.list_alerts() == alerts