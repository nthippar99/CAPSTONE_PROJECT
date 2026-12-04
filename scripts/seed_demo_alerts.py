"""Seed or remove the Hands-on 7 demo alerts after backing up the database."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.database import get_session
from app.db.models import AlertRow, DeviceRow

DEMO_MESSAGES = (
    '[NetPulse Hands-on 7 DEMO 01] Repeated connectivity alert',
    '[NetPulse Hands-on 7 DEMO 02] Repeated connectivity alert',
    '[NetPulse Hands-on 7 DEMO 03] Repeated connectivity alert',
    '[NetPulse Hands-on 7 DEMO 04] Device health alert',
)


def seed_demo_alerts(session: Session) -> tuple[int, list[int]]:
    devices = session.scalars(select(DeviceRow).order_by(DeviceRow.device_id).limit(2)).all()
    if not devices:
        raise ValueError('At least one existing device is required to seed demo alerts')
    existing = {
        alert.message: alert for alert in session.scalars(
            select(AlertRow).where(AlertRow.message.in_(DEMO_MESSAGES))
        ).all()
    }
    inserted = 0
    for index, message in enumerate(DEMO_MESSAGES):
        if message not in existing:
            alert = AlertRow(
                device_id=devices[1 if index == 3 and len(devices) > 1 else 0].device_id,
                message=message,
                timestamp=datetime.now(timezone.utc),
            )
            session.add(alert)
            session.flush()
            existing[message] = alert
            inserted += 1
    return inserted, [existing[message].id for message in DEMO_MESSAGES]


def cleanup_demo_alerts(session: Session) -> int:
    result = session.execute(delete(AlertRow).where(AlertRow.message.in_(DEMO_MESSAGES)))
    return result.rowcount


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cleanup', action='store_true', help='Remove only the marked demo alerts')
    args = parser.parse_args()
    with contextmanager(get_session)() as session:
        if args.cleanup:
            print(f'Demo alerts removed: {cleanup_demo_alerts(session)}')
        else:
            inserted, alert_ids = seed_demo_alerts(session)
            print(f'Demo alerts inserted: {inserted}; IDs: {alert_ids}')


if __name__ == '__main__':
    main()