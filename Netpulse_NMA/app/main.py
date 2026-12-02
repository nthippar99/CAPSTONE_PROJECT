from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.routes.devices import root_router, router as devices_router
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError

app = FastAPI(title="Device API")


@app.exception_handler(DeviceAlreadyExistsError)
async def handle_device_already_exists(
	request: Request, exc: DeviceAlreadyExistsError
) -> JSONResponse:
	return JSONResponse(status_code=409, content={"detail": "Device already exists"})


@app.exception_handler(DeviceNotFoundError)
async def handle_device_not_found(
	request: Request, exc: DeviceNotFoundError
) -> JSONResponse:
	return JSONResponse(status_code=404, content={"detail": "Device not found"})


app.include_router(devices_router)
app.include_router(root_router)