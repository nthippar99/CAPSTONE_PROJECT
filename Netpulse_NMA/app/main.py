from fastapi import FastAPI

from app.routes.devices import root_router, router as devices_router

app = FastAPI(title="Device API")
app.include_router(devices_router)
app.include_router(root_router)