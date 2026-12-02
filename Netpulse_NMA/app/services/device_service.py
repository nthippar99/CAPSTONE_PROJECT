from __future__ import annotations

from typing import Literal
from uuid import UUID

from app.events import create_offline_alert, publish_device_event
from app.models import AlertResponse, DeviceCreate, DeviceResponse
from app.repositories.device_repository import DuplicateDeviceError, InMemoryDeviceRepository


class DeviceAlreadyExistsError(Exception):
    pass


class DeviceNotFoundError(Exception):
    pass


class DeviceService:
    def __init__(self, repository: InMemoryDeviceRepository) -> None:
        self.repository = repository

    def list(self) -> list[DeviceResponse]:
        return self.repository.list_devices()

    def list_alerts(self) -> list[AlertResponse]:
        return self.repository.list_alerts()

    def get(self, device_id: UUID) -> DeviceResponse:
        device = self.repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        return device

    def register(self, data: DeviceCreate) -> DeviceResponse:
        try:
            device = self.repository.add_device(data)
        except DuplicateDeviceError as error:
            raise DeviceAlreadyExistsError(data.device_id) from error
        publish_device_event("created", device)
        return device

    def update_status(
        self, device_id: UUID, status: Literal["online", "offline"]
    ) -> DeviceResponse:
        result = self.repository.update_status_with_previous(device_id, status)
        return self._finish_update(device_id, result)

    def update_device(self, device_id: UUID, data: DeviceCreate) -> DeviceResponse:
        result = self.repository.update_with_previous(device_id, data)
        return self._finish_update(device_id, result)

    def _finish_update(
        self, device_id: UUID, result: tuple[DeviceResponse, DeviceResponse] | None
    ) -> DeviceResponse:
        if result is None:
            raise DeviceNotFoundError(device_id)
        previous, device = result
        if previous.status == "online" and device.status == "offline":
            create_offline_alert(self.repository, device_id)
        publish_device_event("updated", device)
        return device

    def delete_device(self, device_id: UUID) -> None:
        device = self.repository.delete(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        publish_device_event("deleted", device)