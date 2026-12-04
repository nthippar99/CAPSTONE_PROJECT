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

## Run NetPulse

From the `Netpulse_NMA` project directory, install dependencies and start the server:

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open Swagger UI at http://127.0.0.1:8000/docs. The generated OpenAPI schema is
available at http://127.0.0.1:8000/openapi.json.

## Structured Logs

Application logs are newline-delimited JSON. `request_id` identifies one HTTP
request and correlates its log events; it is also returned in the `X-Request-ID`
response header. `device_id` identifies a device and can occur in events from
different requests. The two IDs serve different purposes.

Successful operations and request completions use `INFO`. Handled domain errors
such as not-found and conflict responses use `WARNING`. Unexpected failures use
`ERROR` and include an exception type and stack trace. A request-completion event
includes the method, route template when available, status code, elapsed time in
milliseconds, timestamp, and request ID; query strings are omitted.

For example, the following events from an online-to-offline transition share a
request ID and device ID:

```json
{"event":"offline_alert_created","level":"info","timestamp":"2026-12-04T05:39:07Z","request_id":"lab-trace-401","device_id":"<device-uuid>"}
{"event":"device_status_changed","level":"info","timestamp":"2026-12-04T05:39:07Z","request_id":"lab-trace-401","device_id":"<device-uuid>"}
{"event":"request_completed","level":"info","timestamp":"2026-12-04T05:39:07Z","request_id":"lab-trace-401","method":"PATCH","path":"/devices/{device_id}/status","status_code":200,"duration_ms":28.0}
```

The formatter redacts top-level fields named `password`, `token`, `api_key`,
`authorization`, or `secret`, matched case-insensitively. This is only a
last-resort safety net. Developers must not log credentials, connection URLs,
whole request or response bodies, personal data, raw exception strings that may
contain secrets, or nested sensitive structures. Nested values are not traversed
or redacted; keep log fields explicit and safe.

## ASGI Runtime

Uvicorn is the ASGI server; FastAPI is the ASGI application. ASGI supports async
endpoints such as the simulated probe, while the application's SQLAlchemy
sessions and repository operations are synchronous. The probe currently
performs a synchronous SQLAlchemy lookup inside an async handler as a small-lab
trade-off, which can block the event loop during database I/O. For
database-backed handlers, prefer a synchronous `def` route (which FastAPI runs
in a worker thread) or an async database driver. The older WSGI interface is
synchronous and does not provide ASGI's async event-loop model.

## Endpoints

- `GET /devices`: list devices.
- `GET /devices/summary`: summarize device counts and types.
- `POST /devices`: register a device.
- `GET /devices/{device_id}`: retrieve a device.
- `GET /devices/{device_id}/probe`: simulate a reachability check without changing the device.
- `PUT /devices/{device_id}`: replace a device's details.
- `PATCH /devices/{device_id}/status`: update its status.
- `DELETE /devices/{device_id}`: delete a device.
- `GET /alerts`: list offline alerts.
- `GET /analytics/devices`: read device and alert analytics.
- `GET /health`: check API health.

Device IDs are UUIDs. Omit `device_id` when registering a device to generate one automatically; supplied IDs must be valid UUIDs.

## Device Analytics

`GET /analytics/devices` returns overall device and alert totals, counts by
device type and status, alert counts for every device, devices with more than
one alert, and the most recent alert per device. The newest timestamp wins;
the alert ID breaks ties. The `alerts.device_id` value is joined to
`devices.device_id`; there is no declared foreign key. Alerts whose device no
longer exists are included in `total_alerts`, but not in per-device lists.
All lists are empty for an empty database. Existing inventory and alerts are
not modified by this endpoint.

The queries use `COUNT`, `GROUP BY`, a left join for zero-alert devices, an
inner join and `HAVING` for repeated alerts, and a correlated latest-alert
subquery. SQLite's query planner uses the device primary-key index and may use
an automatic alert index or temporary grouping/sorting structures. No permanent
index is added for the current small dataset; inspect `EXPLAIN QUERY PLAN` and
measure again before indexing a larger database.

### Demo Alerts

Before writing demo data, back up `netpulse.db` using SQLite's online backup API.
For example, from the project directory choose a new backup path and run:

```bash
python -c "import sqlite3; src=sqlite3.connect('file:netpulse.db?mode=ro', uri=True); dst=sqlite3.connect('netpulse-backup.db'); src.backup(dst); dst.close(); src.close()"
python -m scripts.seed_demo_alerts
python -m scripts.seed_demo_alerts
```

The seed requires at least one existing device. It adds four explicitly marked
demo alerts, with three assigned to one device, and a second run skips existing
markers. It does not update devices or existing alerts. To remove only the four
exact demo markers, run `python -m scripts.seed_demo_alerts --cleanup` after
making a backup. Never include a database backup in a source archive.

## Try an Alert

1. In Swagger, use `POST /devices` to register an online device:

	```json
	{"name": "Core Router", "device_type": "router", "ip_address": "192.168.1.1", "status": "online"}
	```

2. Copy the returned `device_id`, then use `PATCH /devices/{device_id}/status`
	twice with `{"status": "offline"}`.
3. Use `GET /alerts` to see one alert for that transition. Existing alerts from
	earlier requests persist across server restarts.

## SQLite CRUD Demo

Run `python -m examples.sqlite_crud_demo` from the project directory to see
create, read, update, and delete operations against a temporary SQLite database.
The demo does not modify the application's database.

## Screenshots

Swagger UI lists the device operations:

![Swagger UI device endpoints](evidence/01-swagger-endpoints.png)

Registering an online device with `POST /devices` returns `201 Created`:

![Swagger device registration request and response](evidence/02-registration.png)

The first offline update changes the device status and creates an alert:

![First offline status update response](evidence/03-offline-first.png)

Repeating the offline update returns successfully without creating another alert:

![Repeated offline status update response](evidence/04-offline-second.png)

`GET /alerts` shows the single alert and its UTC timestamp:

![Swagger alerts response](evidence/05-alerts.png)

## Tests

Run the test suite from the project directory:

```bash
python -m pytest -q
```