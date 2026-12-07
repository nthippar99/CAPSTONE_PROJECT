from contextlib import asynccontextmanager
import re
import time
import traceback
from uuid import UUID, uuid4

import structlog
from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from app.config import get_cors_origins, get_jwt_secret_key
from app.db import models
from app.db.database import Base, engine
from app.logging_config import configure_logging
from app.routes.auth import router as auth_router
from app.routes.devices import root_router, router as devices_router
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError


@asynccontextmanager
async def lifespan(app: FastAPI):
	get_jwt_secret_key()
	configure_logging()
	Base.metadata.create_all(bind=engine)
	yield


app = FastAPI(title="Device API", lifespan=lifespan)
app.add_middleware(
	CORSMiddleware,
	allow_origins=get_cors_origins(),
	allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
	allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
	expose_headers=["X-Request-ID"],
)
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")
logger = structlog.get_logger(__name__)


def _set_response_headers(request: Request, response: Response) -> None:
	response.headers["X-Request-ID"] = request.state.request_id
	response.headers["X-Content-Type-Options"] = "nosniff"
	response.headers["X-Frame-Options"] = "DENY"
	response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
	if getattr(request.scope.get("route"), "path", None) in {"/auth/login", "/auth/me"}:
		response.headers["Cache-Control"] = "no-store"


def _safe_device_id(exc: Exception) -> str:
	if exc.args and isinstance(exc.args[0], UUID):
		return str(exc.args[0])
	return "unknown"


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
	structlog.contextvars.clear_contextvars()
	started_at = time.perf_counter()
	request_id = request.headers.get("X-Request-ID")
	if request_id is None or _REQUEST_ID_PATTERN.fullmatch(request_id) is None:
		request_id = uuid4().hex
	structlog.contextvars.bind_contextvars(request_id=request_id)
	request.state.request_id = request_id

	def log_request_completed(status_code: int) -> None:
		route = request.scope.get("route")
		path = getattr(route, "path", request.url.path)
		logger.info(
			"request_completed",
			method=request.method,
			path=path,
			status_code=status_code,
			duration_ms=round((time.perf_counter() - started_at) * 1000, 3),
		)

	try:
		response = await call_next(request)
	except Exception as exc:
		stack_trace = [
			{"file": frame.filename, "line": frame.lineno, "function": frame.name}
			for frame in traceback.extract_tb(exc.__traceback__)
		]
		logger.exception(
			"request_failed",
			exception_type=type(exc).__name__,
			stack_trace=stack_trace,
		)
		log_request_completed(500)
		raise
	else:
		log_request_completed(response.status_code)
		_set_response_headers(request, response)
		return response
	finally:
		structlog.contextvars.clear_contextvars()


@app.exception_handler(DeviceAlreadyExistsError)
async def handle_device_already_exists(
	request: Request, exc: DeviceAlreadyExistsError
) -> JSONResponse:
	logger.warning(
		"domain_error",
		error_type=type(exc).__name__,
		device_id=_safe_device_id(exc),
	)
	return JSONResponse(status_code=409, content={"detail": "Device already exists"})


@app.exception_handler(DeviceNotFoundError)
async def handle_device_not_found(
	request: Request, exc: DeviceNotFoundError
) -> JSONResponse:
	logger.warning(
		"domain_error",
		error_type=type(exc).__name__,
		device_id=_safe_device_id(exc),
	)
	return JSONResponse(status_code=404, content={"detail": "Device not found"})


@app.exception_handler(Exception)
async def handle_unexpected_exception(
	request: Request, exc: Exception
) -> PlainTextResponse:
	response = PlainTextResponse("Internal Server Error", status_code=500)
	_set_response_headers(request, response)
	return response


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(
	request: Request, exc: RequestValidationError
) -> JSONResponse:
	if getattr(request.scope.get("route"), "path", None) == "/auth/login":
		# Default FastAPI validation errors may include the submitted input.
		return JSONResponse(status_code=422, content={"detail": "Invalid login request"})
	return await request_validation_exception_handler(request, exc)


app.include_router(devices_router)
app.include_router(root_router)
app.include_router(auth_router)