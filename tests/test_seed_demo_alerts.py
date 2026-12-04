from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.db.models import AlertRow, DeviceRow
from scripts.seed_demo_alerts import DEMO_MESSAGES, cleanup_demo_alerts, seed_demo_alerts


def test_demo_seed_is_repeatable_and_cleanup_preserves_existing_data(sqlite_database):
    _, session_factory = sqlite_database
    first_id, second_id = uuid4(), uuid4()
    with session_factory.begin() as session:
        session.add_all([
            DeviceRow(device_id=first_id, name='First', device_type='router', ip_address='192.0.2.1', status='online'),
            DeviceRow(device_id=second_id, name='Second', device_type='switch', ip_address='192.0.2.2', status='offline'),
            AlertRow(device_id=first_id, message='Existing alert', timestamp=datetime.now(timezone.utc)),
        ])
    with session_factory.begin() as session:
        inserted, ids = seed_demo_alerts(session)
        assert inserted == 4
        assert len(set(ids)) == 4
    with session_factory.begin() as session:
        inserted, repeated_ids = seed_demo_alerts(session)
        assert inserted == 0
        assert repeated_ids == ids
        alerts = session.scalars(select(AlertRow).where(AlertRow.message.in_(DEMO_MESSAGES))).all()
        assert len(alerts) == 4
        assert sorted([sum(alert.device_id == device_id for alert in alerts) for device_id in (first_id, second_id)]) == [1, 3]
        assert cleanup_demo_alerts(session) == 4
    with session_factory() as session:
        assert [alert.message for alert in session.scalars(select(AlertRow)).all()] == ['Existing alert']
        assert len(session.scalars(select(DeviceRow)).all()) == 2


def test_demo_seed_requires_existing_device(sqlite_database):
    _, session_factory = sqlite_database
    with session_factory.begin() as session, pytest.raises(ValueError):
        seed_demo_alerts(session)