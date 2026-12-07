from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import (
    AlertResponse,
    DeviceAlertCount,
    DeviceAnalyticsResponse,
    DeviceCreate,
    DeviceResponse,
)
from app.repositories.contracts import DeviceRepository
from app.repositories.device_repository import DuplicateDeviceError


_DEVICE_GROUPS = (
    select(DeviceRow.device_type, DeviceRow.status, func.count())
    .group_by(DeviceRow.device_type, DeviceRow.status)
    .order_by(DeviceRow.device_type, DeviceRow.status)
)
_TOTAL_ALERTS = select(func.count()).select_from(AlertRow)
_ALERT_COUNT = func.count(AlertRow.id)
_DEVICE_ALERT_COUNTS = (
    select(DeviceRow.device_id, _ALERT_COUNT)
    .outerjoin(AlertRow, AlertRow.device_id == DeviceRow.device_id)
    .group_by(DeviceRow.device_id)
    .order_by(DeviceRow.device_id)
)
_REPEATED_ALERT_DEVICES = (
    select(DeviceRow.device_id, _ALERT_COUNT)
    .join(AlertRow, AlertRow.device_id == DeviceRow.device_id)
    .group_by(DeviceRow.device_id)
    .having(_ALERT_COUNT >= 2)
    .order_by(_ALERT_COUNT.desc(), DeviceRow.device_id)
)

# Sort each device's newest alert first; a change in device_id starts a new group.
_ORDERED_ALERTS = (
    select(
        AlertRow.id,
        func.lag(AlertRow.device_id)
        .over(order_by=(AlertRow.device_id, AlertRow.timestamp.desc(), AlertRow.id.desc()))
        .label("previous_device_id"),
    )
    .subquery()
)
_LATEST_ALERTS = (
    select(AlertRow)
    .join(DeviceRow, DeviceRow.device_id == AlertRow.device_id)
    .join(
        _ORDERED_ALERTS,
        and_(
            _ORDERED_ALERTS.c.id == AlertRow.id,
            or_(
                _ORDERED_ALERTS.c.previous_device_id.is_(None),
                _ORDERED_ALERTS.c.previous_device_id != AlertRow.device_id,
            ),
        ),
    )
    .order_by(AlertRow.timestamp.desc(), AlertRow.id.desc())
)


class SQLAlchemyDeviceRepository(DeviceRepository):
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_devices(self) -> list[DeviceResponse]:
        rows = self.session.scalars(select(DeviceRow)).all()
        return [self._to_device_response(row) for row in rows]

    def get_device(self, device_id: UUID) -> DeviceResponse | None:
        row = self.session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        return self._to_device_response(row) if row is not None else None

    def add_device(self, data: DeviceCreate) -> DeviceResponse:
        existing = self.session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == data.device_id)
        )
        if existing is not None:
            raise DuplicateDeviceError(data.device_id)

        row = DeviceRow(
            device_id=data.device_id,
            name=data.name,
            device_type=data.device_type,
            ip_address=str(data.ip_address),
            status=data.status,
        )
        self.session.add(row)
        self.session.flush()
        return self._to_device_response(row)

    def update_status(
        self, device_id: UUID, status: Literal["online", "offline"]
    ) -> DeviceResponse | None:
        result = self.update_status_with_previous(device_id, status)
        return result[1] if result is not None else None

    def update_status_with_previous(
        self, device_id: UUID, status: Literal["online", "offline"]
    ) -> tuple[DeviceResponse, DeviceResponse] | None:
        row = self.session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        if row is None:
            return None

        previous = self._to_device_response(row)
        row.status = status
        return previous, self._to_device_response(row)

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        timestamp = self._to_utc(alert.timestamp)
        self.session.add(
            AlertRow(
                device_id=alert.device_id,
                message=alert.message,
                timestamp=timestamp,
            )
        )
        self.session.flush()
        return alert.model_copy(update={"timestamp": timestamp}, deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        rows = self.session.scalars(select(AlertRow)).all()
        return [self._to_alert_response(row) for row in rows]

    def get_device_analytics(self) -> DeviceAnalyticsResponse:
        counts_by_type: dict[str, int] = {}
        counts_by_status: dict[str, int] = {}
        for device_type, status, count in self.session.execute(_DEVICE_GROUPS):
            counts_by_type[device_type] = counts_by_type.get(device_type, 0) + count
            counts_by_status[status] = counts_by_status.get(status, 0) + count

        return DeviceAnalyticsResponse(
            total_devices=sum(counts_by_status.values()),
            online_count=counts_by_status.get("online", 0),
            offline_count=counts_by_status.get("offline", 0),
            counts_by_type=counts_by_type,
            counts_by_status=counts_by_status,
            total_alerts=self.session.execute(_TOTAL_ALERTS).scalar_one(),
            alert_counts_per_device=[
                DeviceAlertCount(device_id=device_id, alert_count=count)
                for device_id, count in self.session.execute(_DEVICE_ALERT_COUNTS)
            ],
            repeated_alert_devices=[
                DeviceAlertCount(device_id=device_id, alert_count=count)
                for device_id, count in self.session.execute(_REPEATED_ALERT_DEVICES)
            ],
            latest_alerts=[
                self._to_alert_response(row)
                for row in self.session.scalars(_LATEST_ALERTS)
            ],
        )

    def update(self, device_id: UUID, data: DeviceCreate) -> DeviceResponse | None:
        result = self.update_with_previous(device_id, data)
        return result[1] if result is not None else None

    def update_with_previous(
        self, device_id: UUID, data: DeviceCreate
    ) -> tuple[DeviceResponse, DeviceResponse] | None:
        row = self.session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        if row is None:
            return None

        previous = self._to_device_response(row)
        row.name = data.name
        row.device_type = data.device_type
        row.ip_address = str(data.ip_address)
        row.status = data.status
        return previous, self._to_device_response(row)

    def delete(self, device_id: UUID) -> DeviceResponse | None:
        row = self.session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device_id)
        )
        if row is None:
            return None

        device = self._to_device_response(row)
        self.session.delete(row)
        self.session.flush()
        return device

    @staticmethod
    def _to_device_response(row: DeviceRow) -> DeviceResponse:
        return DeviceResponse(
            device_id=row.device_id,
            name=row.name,
            device_type=row.device_type,
            ip_address=row.ip_address,
            status=row.status,
        )

    @staticmethod
    def _to_alert_response(row: AlertRow) -> AlertResponse:
        return AlertResponse(
            device_id=row.device_id,
            message=row.message,
            timestamp=SQLAlchemyDeviceRepository._to_utc(row.timestamp),
        )

    @staticmethod
    def _to_utc(timestamp: datetime) -> datetime:
        if timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=timezone.utc)
        return timestamp.astimezone(timezone.utc)