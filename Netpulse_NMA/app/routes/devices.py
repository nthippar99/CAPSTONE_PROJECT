from typing import Any, Literal
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.auth import get_current_user, require_admin
from app.db.database import get_session
from app.models import (
    AlertResponse,
    DeviceAnalyticsResponse,
    DeviceCreate,
    DeviceResponse,
    DeviceSummaryResponse,
    StatusUpdate,
)
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService, MAX_PAGE_SIZE
from app.services.probe import simulate_device_probe

router = APIRouter(prefix="/devices", tags=["devices"])
root_router = APIRouter()
logger = structlog.get_logger(__name__)


def get_device_service(
    session: Any = Depends(get_session, scope="function"),
) -> DeviceService:
    return DeviceService(SQLAlchemyDeviceRepository(session))


@root_router.get("/health", response_model=dict[str, Literal["ok"]], tags=["health"])
def health() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}


@root_router.get(
    "/alerts", response_model=list[AlertResponse], tags=["alerts"],
    dependencies=[Depends(get_current_user)],
)
def list_alerts(service: DeviceService = Depends(get_device_service)) -> list[AlertResponse]:
    return service.list_alerts()


@root_router.get(
    "/analytics/devices", response_model=DeviceAnalyticsResponse, tags=["analytics"],
    dependencies=[Depends(get_current_user)],
)
def get_device_analytics(
    session: Session = Depends(get_session, scope="function"),
) -> DeviceAnalyticsResponse:
    return SQLAlchemyDeviceRepository(session).get_device_analytics()


@router.get("", response_model=list[DeviceResponse], dependencies=[Depends(get_current_user)])
def list_devices(
    status: Literal["online", "offline"] | None = None,
    device_type: Literal["router", "switch", "server"] | None = None,
    search: str | None = Query(default=None, max_length=100),
    limit: int | None = Query(default=None, ge=1, le=MAX_PAGE_SIZE),
    offset: int | None = Query(default=None, ge=0),
    service: DeviceService = Depends(get_device_service),
) -> list[DeviceResponse]:
    return service.list(
        status=status,
        device_type=device_type,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/summary", response_model=DeviceSummaryResponse, dependencies=[Depends(get_current_user)]
)
def get_device_summary(
    service: DeviceService = Depends(get_device_service),
) -> DeviceSummaryResponse:
    return service.get_device_summary()


@router.get("/{device_id}/probe", dependencies=[Depends(get_current_user)])
async def probe_device(
    device_id: UUID, service: DeviceService = Depends(get_device_service)
) -> dict[str, str | bool]:
    service.get_device(device_id)
    return await simulate_device_probe(str(device_id))


@router.post(
    "", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Device already exists"}},
    dependencies=[Depends(require_admin)],
)
def create_device(
    data: DeviceCreate, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    logger.info("device_registration_requested", device_id=str(data.device_id))
    return service.register(data)


@router.get(
    "/{device_id}", response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
    dependencies=[Depends(get_current_user)],
)
def get_device(
    device_id: UUID, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    return service.get(device_id)


@router.put(
    "/{device_id}", response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
    dependencies=[Depends(require_admin)],
)
def update_device(
    device_id: UUID, data: DeviceCreate, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    return service.update_device(device_id, data)


@router.patch(
    "/{device_id}/status", response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
    dependencies=[Depends(require_admin)],
)
def update_device_status(
    device_id: UUID, data: StatusUpdate, service: DeviceService = Depends(get_device_service)
) -> DeviceResponse:
    return service.update_status(device_id, data.status)


@router.delete(
    "/{device_id}", status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"description": "Device not found"}},
    dependencies=[Depends(require_admin)],
)
def delete_device(
    device_id: UUID, service: DeviceService = Depends(get_device_service)
) -> Response:
    service.delete_device(device_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)