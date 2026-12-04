from datetime import datetime
from ipaddress import IPv4Address
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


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


class DeviceTypeAnalytics(BaseModel):
    device_type: str
    total: int
    online: int
    offline: int


class DeviceAlertCount(BaseModel):
    device_id: UUID
    name: str
    alert_count: int


class LatestDeviceAlert(BaseModel):
    id: int
    device_id: UUID
    name: str
    message: str
    timestamp: datetime


class DeviceAnalyticsResponse(BaseModel):
    total_devices: int
    online_devices: int
    offline_devices: int
    by_device_type: list[DeviceTypeAnalytics]
    total_alerts: int
    alerts_per_device: list[DeviceAlertCount]
    repeated_alert_devices: list[DeviceAlertCount]
    latest_alerts: list[LatestDeviceAlert]