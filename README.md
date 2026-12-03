# Netpulse NMA

Netpulse NMA is a FastAPI application for managing a network device inventory
and recording alerts when a device's reported status changes.

## Features

- Register, list, retrieve, update, and delete routers, switches, and servers.
- Store each device's name, type, IPv4 address, unique ID, and online/offline status.
- Create a UTC-timestamped alert when an existing device changes from online to offline.
- Avoid alerts for an initially offline device or repeated offline updates.
- Publish device changes to the application log and expose interactive Swagger documentation.
- Accept reported status updates through the API; the application does not automatically probe devices.
- Persist devices and alerts in the local SQLite database so they survive server restarts.

## Project Structure

- `app/main.py`: creates the FastAPI application and registers its routes.
- `app/models.py`: defines and validates device, status, and alert data.
- `app/routes/`: handles HTTP requests and maps service errors to HTTP responses.
- `app/services/`: coordinates device operations and applies the offline alert rule.
- `app/repositories/`: provides SQLAlchemy and in-memory device repositories.
- `app/events.py`: logs device changes and records offline alerts through the repository.
- `tests/`: contains API, repository, and service tests.
- `evidence/`: contains submission screenshots and test results.

The service receives its repository as a dependency. The SQLAlchemy and
in-memory repositories implement the same contract, leaving service business
rules unchanged.

## Setup

From the `Netpulse_NMA` project directory, install dependencies and start the server:

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open Swagger UI at http://127.0.0.1:8000/docs. The generated OpenAPI schema is
available at http://127.0.0.1:8000/openapi.json.

## ASGI Runtime

Uvicorn is the ASGI server; FastAPI is the ASGI application. ASGI supports async
endpoints such as the simulated probe. The probe currently performs a
synchronous SQLAlchemy lookup inside an async handler as a small-lab trade-off;
for database-backed handlers, prefer a synchronous `def` route (which FastAPI
runs in a worker thread) or an async database driver. The older WSGI interface
is synchronous and does not provide ASGI's async event-loop model.

## Endpoints

- `GET /devices`: list devices.
- `POST /devices`: register a device.
- `GET /devices/{device_id}`: retrieve a device.
- `PUT /devices/{device_id}`: replace a device's details.
- `PATCH /devices/{device_id}/status`: update its status.
- `DELETE /devices/{device_id}`: delete a device.
- `GET /alerts`: list offline alerts.
- `GET /health`: check API health.

## Try an Alert

1. In Swagger, use `POST /devices` to register an online device:

	```json
	{"name": "Core Router", "device_type": "router", "ip_address": "192.168.1.1", "status": "online"}
	```

2. Copy the returned `device_id`, then use `PATCH /devices/{device_id}/status`
	twice with `{"status": "offline"}`.
3. Use `GET /alerts` to see one alert for that transition. Existing alerts from
	earlier requests remain until the server restarts.

## Tests

Run the test suite from the project directory:

```bash
python -m pytest -q
```