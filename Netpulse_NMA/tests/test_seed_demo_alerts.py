from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from uuid import UUID

import pytest
from sqlalchemy import select

from app.db.models import AlertRow, DeviceRow
from scripts.seed_demo_alerts import DEMO_ALERTS, manage_demo_alerts


def test_demo_seed_backup_repeatability_analytics_and_cleanup(client, sqlite_database, tmp_path):
    engine, session_factory = sqlite_database
    db_path = Path(engine.url.database)
    backup_dir = tmp_path / "backups"
    target_id, quiet_id = UUID(int=1), UUID(int=2)
    unrelated_message = DEMO_ALERTS[0][0]
    with session_factory.begin() as session:
        session.add_all([
            DeviceRow(device_id=target_id, name="Repeat router", device_type="router",
                      ip_address="192.0.2.1", status="online"),
            DeviceRow(device_id=quiet_id, name="Quiet switch", device_type="switch",
                      ip_address="192.0.2.2", status="offline"),
            # Even an identical message is not a seed record without its exact timestamp.
            AlertRow(id=100, device_id=target_id, message=unrelated_message,
                     timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc)),
        ])

    first = manage_demo_alerts(db_path, backup_dir)
    second = manage_demo_alerts(db_path, backup_dir)
    assert first.inserted_ids == (101, 102)
    assert second.inserted_ids == ()
    assert second.existing_ids == first.inserted_ids
    assert first.backup_path != second.backup_path
    with closing(sqlite3.connect(first.backup_path)) as backup:
        assert backup.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert backup.execute("SELECT id FROM alerts").fetchall() == [(100,)]
        assert backup.execute("SELECT COUNT(*) FROM devices").fetchone() == (2,)

    response = client.get("/analytics/devices")
    assert response.status_code == 200
    report = response.json()
    assert report["total_alerts"] == 3
    assert report["alert_counts_per_device"] == [
        {"device_id": str(target_id), "alert_count": 3},
        {"device_id": str(quiet_id), "alert_count": 0},
    ]
    assert report["repeated_alert_devices"] == report["alert_counts_per_device"][:1]
    assert report["latest_alerts"] == [{
        "device_id": str(target_id),
        "message": DEMO_ALERTS[1][0],
        "timestamp": "2026-01-01T12:05:00Z",
    }]

    cleanup = manage_demo_alerts(db_path, backup_dir, cleanup=True)
    assert cleanup.removed_ids == first.inserted_ids
    assert manage_demo_alerts(db_path, backup_dir, cleanup=True).removed_ids == ()
    with session_factory() as session:
        assert session.scalars(select(AlertRow.id)).all() == [100]
        assert [(row.name, row.status) for row in session.scalars(
            select(DeviceRow).order_by(DeviceRow.device_id)
        )] == [("Repeat router", "online"), ("Quiet switch", "offline")]


def test_demo_seed_empty_inventory_creates_backup_but_no_rows(sqlite_database, tmp_path):
    engine, session_factory = sqlite_database
    result = manage_demo_alerts(Path(engine.url.database), tmp_path / "backups")
    assert result.no_devices
    assert result.backup_path.is_file()
    with session_factory() as session:
        assert session.scalars(select(AlertRow)).all() == []


def test_demo_seed_refuses_missing_alert_schema(tmp_path):
    db_path = tmp_path / "no-alerts.db"
    backup_dir = tmp_path / "backups"
    with closing(sqlite3.connect(db_path)) as db:
        db.execute("CREATE TABLE devices (device_id CHAR(32) PRIMARY KEY)")
    before = db_path.read_bytes()

    with pytest.raises(ValueError, match="alerts is missing required columns"):
        manage_demo_alerts(db_path, backup_dir)

    assert db_path.read_bytes() == before
    assert not backup_dir.exists()


def test_demo_seed_refuses_to_write_when_backup_fails(sqlite_database, tmp_path):
    engine, session_factory = sqlite_database
    backup_dir = tmp_path / "not-a-directory"
    backup_dir.touch()
    with session_factory.begin() as session:
        session.add(DeviceRow(
            device_id=UUID(int=1), name="Device", device_type="router",
            ip_address="192.0.2.1", status="online",
        ))
    with pytest.raises(FileExistsError):
        manage_demo_alerts(Path(engine.url.database), backup_dir)
    with session_factory() as session:
        assert session.scalars(select(AlertRow)).all() == []
