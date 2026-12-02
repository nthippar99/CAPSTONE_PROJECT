from threading import Lock
from typing import Literal
from uuid import UUID

from app.models import AlertResponse, DeviceCreate, DeviceResponse


class DuplicateDeviceError(Exception):
    pass


class InMemoryDeviceRepository:
    def __init__(self) -> None:
        self._devices: dict[UUID, DeviceResponse] = {}
        self._alerts: list[AlertResponse] = []
        self._lock = Lock()

    def list_devices(self) -> list[DeviceResponse]:
        with self._lock:
            return [device.model_copy(deep=True) for device in self._devices.values()]

    def get_device(self, device_id: UUID) -> DeviceResponse | None:
        with self._lock:
            device = self._devices.get(device_id)
            return device.model_copy(deep=True) if device is not None else None

    def add_device(self, data: DeviceCreate) -> DeviceResponse:
        device = DeviceResponse(**data.model_dump())
        with self._lock:
            if device.device_id in self._devices:
                raise DuplicateDeviceError(device.device_id)
            self._devices[device.device_id] = device
        return device.model_copy(deep=True)

    def update_status(
        self, device_id: UUID, status: Literal["online", "offline"]
    ) -> DeviceResponse | None:
        result = self.update_status_with_previous(device_id, status)
        return result[1] if result is not None else None

    def update_status_with_previous(
        self, device_id: UUID, status: Literal["online", "offline"]
    ) -> tuple[DeviceResponse, DeviceResponse] | None:
        with self._lock:
            device = self._devices.get(device_id)
            if device is None:
                return None
            updated = DeviceResponse(**{**device.model_dump(), "status": status})
            self._devices[device_id] = updated
            return device.model_copy(deep=True), updated.model_copy(deep=True)

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        with self._lock:
            stored = alert.model_copy(deep=True)
            self._alerts.append(stored)
            return stored.model_copy(deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        with self._lock:
            return [alert.model_copy(deep=True) for alert in self._alerts]

    def update(self, device_id: UUID, data: DeviceCreate) -> DeviceResponse | None:
        result = self.update_with_previous(device_id, data)
        return result[1] if result is not None else None

    def update_with_previous(
        self, device_id: UUID, data: DeviceCreate
    ) -> tuple[DeviceResponse, DeviceResponse] | None:
        with self._lock:
            previous = self._devices.get(device_id)
            if previous is None:
                return None
            device = DeviceResponse(device_id=device_id, **data.model_dump(exclude={"device_id"}))
            self._devices[device_id] = device
            return previous.model_copy(deep=True), device.model_copy(deep=True)

    def delete(self, device_id: UUID) -> DeviceResponse | None:
        with self._lock:
            return self._devices.pop(device_id, None)