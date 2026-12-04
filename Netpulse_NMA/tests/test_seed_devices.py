from uuid import uuid4

from sqlalchemy import select

import app.db.database as database
from app.db.models import DeviceRow
from scripts.seed_devices import SEED_DEVICES, main as seed_main


def test_seed_devices_is_idempotent_and_preserves_unrelated_rows(
    sqlite_database, monkeypatch, capsys
):
    _, session_factory = sqlite_database
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    unrelated_id = uuid4()
    with session_factory.begin() as session:
        session.add(
            DeviceRow(
                device_id=unrelated_id,
                name="Unrelated Existing Router",
                device_type="router",
                ip_address="203.0.113.250",
                status="offline",
            )
        )

    seed_main()
    assert capsys.readouterr().out.strip() == (
        "Seed complete: inserted=15, skipped=0"
    )
    seed_main()
    assert capsys.readouterr().out.strip() == (
        "Seed complete: inserted=0, skipped=15"
    )

    with session_factory() as session:
        devices = session.scalars(select(DeviceRow)).all()

    assert len(devices) == 16
    by_name = {device.name: device for device in devices}
    for name, device_type, ip_address, status in SEED_DEVICES:
        device = by_name[name]
        assert device.device_type == device_type
        assert device.ip_address == ip_address
        assert device.status == status
    unrelated = by_name["Unrelated Existing Router"]
    assert unrelated.device_id == unrelated_id
    assert unrelated.ip_address == "203.0.113.250"
    assert unrelated.status == "offline"