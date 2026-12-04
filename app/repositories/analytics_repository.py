from datetime import timezone

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db.models import AlertRow, DeviceRow
from app.models import (
    DeviceAlertCount,
    DeviceAnalyticsResponse,
    DeviceTypeAnalytics,
    LatestDeviceAlert,
)


class AnalyticsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def devices(self) -> DeviceAnalyticsResponse:
        counts = self.session.execute(select(
            func.count(DeviceRow.device_id),
            func.count(case((DeviceRow.status == 'online', 1))),
            func.count(case((DeviceRow.status == 'offline', 1))),
        )).one()
        grouped = self.session.execute(
            select(
                DeviceRow.device_type,
                func.count(DeviceRow.device_id),
                func.count(case((DeviceRow.status == 'online', 1))),
                func.count(case((DeviceRow.status == 'offline', 1))),
            ).group_by(DeviceRow.device_type).order_by(DeviceRow.device_type)
        ).all()
        alert_count = func.count(AlertRow.id)
        per_device = self.session.execute(
            select(DeviceRow.device_id, DeviceRow.name, alert_count)
            .outerjoin(AlertRow, DeviceRow.device_id == AlertRow.device_id)
            .group_by(DeviceRow.device_id, DeviceRow.name)
            .order_by(DeviceRow.name, DeviceRow.device_id)
        ).all()
        repeated = self.session.execute(
            select(DeviceRow.device_id, DeviceRow.name, alert_count)
            .join(AlertRow, DeviceRow.device_id == AlertRow.device_id)
            .group_by(DeviceRow.device_id, DeviceRow.name)
            .having(alert_count > 1)
            .order_by(alert_count.desc(), DeviceRow.name, DeviceRow.device_id)
        ).all()
        newer = aliased(AlertRow)
        newer_alert_exists = select(newer.id).where(
            newer.device_id == AlertRow.device_id,
            or_(
                newer.timestamp > AlertRow.timestamp,
                and_(newer.timestamp == AlertRow.timestamp, newer.id > AlertRow.id),
            ),
        ).correlate(AlertRow).exists()
        latest = self.session.execute(
            select(AlertRow.id, AlertRow.device_id, DeviceRow.name,
                   AlertRow.message, AlertRow.timestamp)
            .join(DeviceRow, DeviceRow.device_id == AlertRow.device_id)
            .where(~newer_alert_exists)
            .order_by(AlertRow.timestamp.desc(), AlertRow.id.desc())
        ).all()
        return DeviceAnalyticsResponse(
            total_devices=counts[0], online_devices=counts[1], offline_devices=counts[2],
            by_device_type=[DeviceTypeAnalytics(device_type=row[0], total=row[1], online=row[2], offline=row[3]) for row in grouped],
            total_alerts=self.session.scalar(select(func.count(AlertRow.id))) or 0,
            alerts_per_device=[DeviceAlertCount(device_id=row[0], name=row[1], alert_count=row[2]) for row in per_device],
            repeated_alert_devices=[DeviceAlertCount(device_id=row[0], name=row[1], alert_count=row[2]) for row in repeated],
            latest_alerts=[LatestDeviceAlert(id=row[0], device_id=row[1], name=row[2], message=row[3], timestamp=row[4].replace(tzinfo=timezone.utc) if row[4].tzinfo is None else row[4].astimezone(timezone.utc)) for row in latest],
        )