from typing import Any

from fastapi import APIRouter, Depends

from app.db.database import get_session
from app.models import DeviceAnalyticsResponse
from app.repositories.analytics_repository import AnalyticsRepository

router = APIRouter(prefix='/analytics', tags=['analytics'])


@router.get('/devices', response_model=DeviceAnalyticsResponse)
def device_analytics(session: Any = Depends(get_session, scope='function')) -> DeviceAnalyticsResponse:
    return AnalyticsRepository(session).devices()