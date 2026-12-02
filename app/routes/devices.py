from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.models import AlertResponse, DeviceCreate, DeviceResponse, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError, DeviceService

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


@router.post(
    "", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Device already exists"}},
)
def create_device(
    data: DeviceCreate, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    try:
        return service.register(data)
    except DeviceAlreadyExistsError:
        raise HTTPException(status_code=409, detail="Device already exists") from None


@router.get(
    "/{device_id}", response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def get_device(
    device_id: UUID, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    try:
        return service.get(device_id)
    except DeviceNotFoundError:
        raise HTTPException(status_code=404, detail="Device not found") from None


@router.put(
    "/{device_id}", response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def update_device(
    device_id: UUID, data: DeviceCreate, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    try:
        return service.update_device(device_id, data)
    except DeviceNotFoundError:
        raise HTTPException(status_code=404, detail="Device not found") from None


@router.patch(
    "/{device_id}/status", response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def update_device_status(
    device_id: UUID, data: StatusUpdate, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    try:
        return service.update_status(device_id, data.status)
    except DeviceNotFoundError:
        raise HTTPException(status_code=404, detail="Device not found") from None


@router.delete(
    "/{device_id}", status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"description": "Device not found"}},
)
def delete_device(
    device_id: UUID, service: DeviceService = Depends(get_device_service)
) -> Response:
    try:
        service.delete_device(device_id)
    except DeviceNotFoundError:
        raise HTTPException(status_code=404, detail="Device not found") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)