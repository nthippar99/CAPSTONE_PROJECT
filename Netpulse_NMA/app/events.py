from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import UUID

import structlog

from app.models import AlertResponse

if TYPE_CHECKING:
    from app.repositories.contracts import DeviceRepository

def create_offline_alert(repository: "DeviceRepository", device_id: UUID) -> None:
    repository.save_alert(AlertResponse(
        device_id=device_id,
        message=f"Device {device_id} went offline",
        timestamp=datetime.now(timezone.utc),
    ))