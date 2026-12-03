from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, DeviceCreate
from app.repositories.device_repository import DuplicateDeviceError
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository


@pytest.fixture
def repository_session(sqlite_database):
    _, session_factory = sqlite_database
    with session_factory() as session:
        yield session


@pytest.fixture
def repository(repository_session):
    return SQLAlchemyDeviceRepository(repository_session)


def make_device(**overrides):
    values = {
        "name": "Router",
        "device_type": "router",
        "ip_address": "192.168.1.1",
    }
    values.update(overrides)
    return DeviceCreate(**values)


def test_device_repository_crud_and_previous_values(repository, repository_session):
    data = make_device()
    assert repository.list_devices() == []
    assert repository.get_device(data.device_id) is None

    device = repository.add_device(data)
    assert device.device_id == data.device_id
    assert str(device.ip_address) == "192.168.1.1"
    assert repository.get_device(device.device_id) == device
    assert repository.list_devices() == [device]
    with pytest.raises(DuplicateDeviceError):
        repository.add_device(data)

    previous, updated = repository.update_status_with_previous(
        device.device_id, "offline"
    )
    assert previous.status == "online"
    assert updated.status == "offline"
    assert repository.update_status(device.device_id, "online").status == "online"
    assert repository.update_status(uuid4(), "offline") is None

    replacement = make_device(
        name="Updated Router", device_type="switch", status="offline"
    )
    previous, updated = repository.update_with_previous(device.device_id, replacement)
    assert previous.name == "Router"
    assert updated.name == "Updated Router"
    assert updated.device_id == device.device_id
    assert repository.update(uuid4(), replacement) is None

    assert repository.delete(uuid4()) is None
    assert repository.delete(device.device_id) == updated
    assert repository.get_device(device.device_id) is None
    assert repository_session.query(DeviceRow).count() == 0


def test_alert_repository_round_trip(repository, repository_session):
    alert = AlertResponse(
        device_id=uuid4(),
        message="Device went offline",
        timestamp=datetime.now(timezone.utc),
    )

    assert repository.save_alert(alert) == alert
    saved_alerts = repository.list_alerts()
    assert len(saved_alerts) == 1
    assert saved_alerts[0] == alert
    assert repository_session.query(AlertRow).count() == 1