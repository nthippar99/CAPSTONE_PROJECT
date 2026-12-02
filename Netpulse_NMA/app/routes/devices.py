from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.models import (
    AlertResponse,
    DeviceCreate,
    DeviceResponse,
    DeviceSummaryResponse,
    StatusUpdate,
)
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import DeviceService
from app.services.probe import simulate_device_probe

router = APIRouter(prefix="/devices", tags=["devices"])
root_router = APIRouter()
_service = DeviceService(InMemoryDeviceRepository())


def get_device_service() -> DeviceService:
    return _service


@root_router.get("/health", response_model=dict[str, Literal["ok"]], tags=["health"])
def health() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}


@root_router.get("/alerts", response_model=list[AlertResponse], tags=["alerts"])
def list_alerts(service: DeviceService = Depends(get_device_service)) -> list[AlertResponse]:
    return service.list_alerts()


@router.get("", response_model=list[DeviceResponse])
def list_devices(service: DeviceService = Depends(get_device_service)) -> list[DeviceResponse]:
    return service.list()


@router.get("/summary", response_model=DeviceSummaryResponse)
def get_device_summary(
    service: DeviceService = Depends(get_device_service),
) -> DeviceSummaryResponse:
    return service.get_device_summary()


@router.get("/{device_id}/probe")
async def probe_device(
    device_id: UUID, service: DeviceService = Depends(get_device_service)
) -> dict[str, str | bool]:
    service.get_device(device_id)
    return await simulate_device_probe(str(device_id))


@router.post(
    "", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Device already exists"}},
)
def create_device(
    data: DeviceCreate, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    return service.register(data)


@router.get(
    "/{device_id}", response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def get_device(
    device_id: UUID, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    return service.get(device_id)


@router.put(
    "/{device_id}", response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def update_device(
    device_id: UUID, data: DeviceCreate, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    return service.update_device(device_id, data)


@router.patch(
    "/{device_id}/status", response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def update_device_status(
    device_id: UUID, data: StatusUpdate, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    return service.update_status(device_id, data.status)


@router.delete(
    "/{device_id}", status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"description": "Device not found"}},
)
def delete_device(
    device_id: UUID, service: DeviceService = Depends(get_device_service)
) -> Response:
    service.delete_device(device_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)