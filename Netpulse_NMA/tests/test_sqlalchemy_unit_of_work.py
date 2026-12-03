from uuid import uuid4

import pytest
from sqlalchemy import select

import app.db.database as database
from app.db.models import AlertRow, DeviceRow
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


def test_offline_transition_rolls_back_status_and_alert_together(
    sqlite_database, monkeypatch
):
    _, session_factory = sqlite_database
    monkeypatch.setattr(database, "SessionLocal", session_factory)

    device_id = uuid4()
    with session_factory.begin() as seed_session:
        seed_session.add(
            DeviceRow(
                device_id=device_id,
                name="Router",
                device_type="router",
                ip_address="192.168.1.1",
                status="online",
            )
        )

    unit_of_work = database.get_session()
    session = next(unit_of_work)
    try:
        service = DeviceService(SQLAlchemyDeviceRepository(session))
        service.update_status(device_id, "offline")

        staged_device = session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        staged_alerts = session.scalars(select(AlertRow)).all()
        assert staged_device is not None
        assert staged_device.status == "offline"
        assert len(staged_alerts) == 1

        with pytest.raises(RuntimeError, match="injected failure"):
            unit_of_work.throw(RuntimeError("injected failure"))
    finally:
        unit_of_work.close()

    with session_factory() as verification_session:
        device = verification_session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        alerts = verification_session.scalars(select(AlertRow)).all()

    assert device is not None
    assert device.status == "online"
    assert alerts == []