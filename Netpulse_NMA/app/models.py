from datetime import datetime
from ipaddress import IPv4Address
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DeviceCreate(BaseModel):
    model_config = ConfigDict(json_schema_extra={
        "examples": [{
            "name": "Core Router",
            "device_type": "router",
            "ip_address": "192.168.1.1",
            "status": "online",
        }]
    })

    device_id: UUID = Field(
        default_factory=uuid4,
        description="UUID identifier; omit to generate one automatically.",
    )
    name: str = Field(min_length=1, max_length=100)
    device_type: Literal["router", "switch", "server"]
    ip_address: IPv4Address
    status: Literal["online", "offline"] = "online"

    @field_validator("name")
    @classmethod
    def reject_blank_name(cls, name: str) -> str:
        if not name.strip():
            raise ValueError("Device name cannot be blank")
        return name


class DeviceResponse(DeviceCreate):
    device_id: UUID


class DeviceSummaryResponse(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    device_types: list[str]


class StatusUpdate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "offline"}]})

    status: Literal["online", "offline"]


class AlertResponse(BaseModel):
    device_id: UUID
    message: str
    timestamp: datetime


class DeviceAlertCount(BaseModel):
    device_id: UUID
    alert_count: int


class DeviceAnalyticsResponse(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    counts_by_type: dict[str, int]
    counts_by_status: dict[str, int]
    total_alerts: int
    alert_counts_per_device: list[DeviceAlertCount]
    repeated_alert_devices: list[DeviceAlertCount]
    latest_alerts: list[AlertResponse]