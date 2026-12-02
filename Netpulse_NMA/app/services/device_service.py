from __future__ import annotations

from typing import Literal
from uuid import UUID

from app.events import create_offline_alert, publish_device_event
from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceSummaryResponse
from app.repositories.contracts import DeviceRepository
from app.repositories.device_repository import DuplicateDeviceError


class DeviceAlreadyExistsError(Exception):
    pass


class DeviceNotFoundError(Exception):
    pass


class DeviceService:
    def __init__(self, repository: DeviceRepository) -> None:
        self.repository = repository

    def list(self) -> list[DeviceResponse]:
        return self.repository.list_devices()

    def get_device_summary(self) -> DeviceSummaryResponse:
        devices = self.repository.list_devices()
        status_counts = {"online": 0, "offline": 0}
        device_types: set[str] = set()

        for device in devices:
            status_counts[device.status] += 1
            device_types.add(device.device_type)

        return DeviceSummaryResponse(
            total_devices=len(devices),
            online_count=status_counts["online"],
            offline_count=status_counts["offline"],
            device_types=sorted(device_types),
        )

    def list_alerts(self) -> list[AlertResponse]:
        return self.repository.list_alerts()

    def get_device(self, device_id: UUID) -> DeviceResponse:
        device = self.repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        return device

    def get(self, device_id: UUID) -> DeviceResponse:
        return self.get_device(device_id)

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