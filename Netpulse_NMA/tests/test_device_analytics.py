from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import event

from app.db.models import AlertRow, DeviceRow
from app.models import DeviceAlertCount
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository

ROUTER, SWITCH, SECOND_ROUTER, SERVER, DELETED = (UUID(int=i) for i in range(1, 6))
NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)
EMPTY_ANALYTICS = {
    "total_devices": 0,
    "online_count": 0,
    "offline_count": 0,
    "counts_by_type": {},
    "counts_by_status": {},
    "total_alerts": 0,
    "alert_counts_per_device": [],
    "repeated_alert_devices": [],
    "latest_alerts": [],
}


@pytest.fixture
def populated_analytics_db(sqlite_database):
    _, session_factory = sqlite_database
    devices = [
        (ROUTER, "router", "online"),
        (SWITCH, "switch", "offline"),
        (SECOND_ROUTER, "router", "offline"),
        (SERVER, "server", "online"),
    ]
    alerts = [
        (ROUTER, "Equal timestamp, lower ID", NOW),
        (SWITCH, "Switch offline", NOW - timedelta(hours=1)),
        (ROUTER, "Equal timestamp, higher ID", NOW),
        (ROUTER, "Later insert, older timestamp", NOW - timedelta(days=1)),
        (SERVER, "Server offline", NOW),
        (SERVER, "Server offline earlier", NOW - timedelta(days=2)),
        (DELETED, "Historical alert for deleted device", NOW + timedelta(days=1)),
    ]
    with session_factory.begin() as session:
        session.add_all(
            DeviceRow(
                device_id=device_id,
                name=device_type,
                device_type=device_type,
                ip_address=f"192.168.1.{i}",
                status=status,
            )
            for i, (device_id, device_type, status) in enumerate(devices, start=1)
        )
        session.add_all(
            AlertRow(device_id=device_id, message=message, timestamp=timestamp)
            for device_id, message, timestamp in alerts
        )


def test_analytics_groups_devices_by_type_and_status(sqlite_database, populated_analytics_db):
    _, session_factory = sqlite_database
    with session_factory() as session:
        result = SQLAlchemyDeviceRepository(session).get_device_analytics()

    assert result.total_devices == 4
    assert result.online_count == result.offline_count == 2
    assert result.counts_by_type == {"router": 2, "server": 1, "switch": 1}
    assert result.counts_by_status == {"online": 2, "offline": 2}


def test_alert_joins_keep_zero_counts_and_filter_repeats(sqlite_database, populated_analytics_db):
    _, session_factory = sqlite_database
    with session_factory() as session:
        result = SQLAlchemyDeviceRepository(session).get_device_analytics()

    assert result.total_alerts == 7
    assert result.alert_counts_per_device == [
        DeviceAlertCount(device_id=ROUTER, alert_count=3),
        DeviceAlertCount(device_id=SWITCH, alert_count=1),
        DeviceAlertCount(device_id=SECOND_ROUTER, alert_count=0),
        DeviceAlertCount(device_id=SERVER, alert_count=2),
    ]
    assert result.repeated_alert_devices == [
        result.alert_counts_per_device[0], result.alert_counts_per_device[3]
    ]


def test_latest_alerts_use_timestamp_then_id(sqlite_database, populated_analytics_db):
    _, session_factory = sqlite_database
    with session_factory() as session:
        result = SQLAlchemyDeviceRepository(session).get_device_analytics()

    assert [(alert.device_id, alert.message, alert.timestamp) for alert in result.latest_alerts] == [
        (SERVER, "Server offline", NOW),
        (ROUTER, "Equal timestamp, higher ID", NOW),
        (SWITCH, "Switch offline", NOW - timedelta(hours=1)),
    ]


def test_analytics_endpoint_returns_empty_results(client):
    response = client.get("/analytics/devices")

    assert response.status_code == 200
    assert response.json() == EMPTY_ANALYTICS


def test_analytics_endpoint_preserves_request_id_and_only_selects(
    client, sqlite_database, populated_analytics_db
):
    engine, _ = sqlite_database
    statements = []

    def capture_sql(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture_sql)
    try:
        response = client.get("/analytics/devices", headers={"X-Request-ID": "analytics-test"})
    finally:
        event.remove(engine, "before_cursor_execute", capture_sql)

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "analytics-test"
    assert statements and all(sql.lstrip().upper().startswith("SELECT ") for sql in statements)
    payload = response.json()
    assert payload.keys() == EMPTY_ANALYTICS.keys()
    assert payload["total_devices"] == 4
    assert payload["total_alerts"] == 7
    assert payload["alert_counts_per_device"][2] == {
        "device_id": str(SECOND_ROUTER),
        "alert_count": 0,
    }
    assert payload["latest_alerts"][0] == {
        "device_id": str(SERVER),
        "message": "Server offline",
        "timestamp": "2026-12-07T00:00:00Z",
    }
