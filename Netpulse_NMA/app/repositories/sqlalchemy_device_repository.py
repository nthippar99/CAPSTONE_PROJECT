from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, DeviceCreate, DeviceResponse
from app.repositories.contracts import DeviceRepository
from app.repositories.device_repository import DuplicateDeviceError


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