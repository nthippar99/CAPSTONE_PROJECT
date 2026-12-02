import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import UUID

from app.models import AlertResponse, DeviceResponse

if TYPE_CHECKING:
    from app.repositories.device_repository import InMemoryDeviceRepository

logger = logging.getLogger(__name__)


def publish_device_event(action: str, device: DeviceResponse) -> None:
    logger.info("device.%s id=%s", action, device.device_id)


def create_offline_alert(repository: "InMemoryDeviceRepository", device_id: UUID) -> None:
    repository.save_alert(AlertResponse(
        device_id=device_id,
        message=f"Device {device_id} went offline",
        timestamp=datetime.now(timezone.utc),
    ))