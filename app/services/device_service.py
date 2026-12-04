from __future__ import annotations

from typing import Literal
from uuid import UUID

import structlog

from app.events import create_offline_alert
from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceSummaryResponse
from app.repositories.contracts import DeviceRepository
from app.repositories.device_repository import DuplicateDeviceError

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

logger = structlog.get_logger(__name__)


class DeviceAlreadyExistsError(Exception):
    pass


class DeviceNotFoundError(Exception):
    pass


class DeviceService:
    def __init__(self, repository: DeviceRepository) -> None:
        self.repository = repository

    def list(
        self,
        status: Literal["online", "offline"] | None = None,
        device_type: Literal["router", "switch", "server"] | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[DeviceResponse]:
        devices = self.repository.list_devices()
        if status is not None:
            devices = [device for device in devices if device.status == status]
        if device_type is not None:
            devices = [
                device for device in devices if device.device_type == device_type
            ]
        if search and search.strip():
            search_term = search.strip().casefold()
            devices = [
                device
                for device in devices
                if search_term
                in " ".join(
                    (
                        device.name,
                        device.device_type,
                        str(device.ip_address),
                        str(device.device_id),
                    )
                ).casefold()
            ]

        devices.sort(key=lambda device: device.device_id)
        if limit is None and offset is None:
            return devices

        page_offset = offset or 0
        page_size = limit if limit is not None else DEFAULT_PAGE_SIZE
        return devices[page_offset : page_offset + page_size]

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
            raise self._device_not_found(device_id)
        return device

    def get(self, device_id: UUID) -> DeviceResponse:
        return self.get_device(device_id)

    def register(self, data: DeviceCreate) -> DeviceResponse:
        try:
            device = self.repository.add_device(data)
        except DuplicateDeviceError as error:
            raise DeviceAlreadyExistsError(data.device_id) from error
        logger.info("device_registered", device_id=str(device.device_id))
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
            raise self._device_not_found(device_id)
        previous, device = result
        if previous.status == "online" and device.status == "offline":
            create_offline_alert(self.repository, device_id)
            logger.info("offline_alert_created", device_id=str(device_id))
        if previous.status != device.status:
            logger.info("device_status_changed", device_id=str(device_id))
        return device

    def delete_device(self, device_id: UUID) -> None:
        device = self.repository.delete(device_id)
        if device is None:
            raise self._device_not_found(device_id)
        logger.info("device_deleted", device_id=str(device.device_id))

    @staticmethod
    def _device_not_found(device_id: UUID) -> DeviceNotFoundError:
        return DeviceNotFoundError(device_id)