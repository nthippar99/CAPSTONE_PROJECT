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
python -m app.config
python -m uvicorn app.main:app --reload --port 8001
```

Open Swagger UI at http://127.0.0.1:8001/docs. The generated OpenAPI schema is
available at http://127.0.0.1:8001/openapi.json.

## User schema and security assessment

On startup, the existing SQLAlchemy `Base.metadata.create_all()` adds the
`users` table to SQLite if missing. It does not replace or alter the `devices`
or `alerts` tables. Accounts are not seeded automatically. Usernames have a unique index,
roles are limited to `admin` and `viewer`, and creation timestamps are UTC.
The schema has a column for password hashes, which the public user response
does not expose.

The [security assessment](../SECURITY_ASSESSMENT.md) records the original
access-control gap, the controls now in place, and deployment follow-ups.

## Backend authentication

`python -m app.config` creates a git-ignored `.env` with a strong random
`JWT_SECRET_KEY` when no key is configured and the file does not already exist.
It never prints the key or overwrites an existing `.env`. If the file exists
without a key, set one in that file or in the process environment before
starting the API. There is no fallback signing key. See [.env.example](.env.example)
for the settings. Keep the actual key private and use a separate key for each
environment.

**Password hashing** uses salted Argon2 to store a one-way password verifier.
**Token signing** uses HS256 to let the API verify that JWT claims were issued
by NetPulse and have not changed. Signing is not encryption; the JWT contains
no password or password hash. Tokens expire after 30 minutes. Protected requests
recheck the account, its active status, and its current role in SQLite.

| Route | No valid token | Viewer | Admin |
| --- | --- | --- | --- |
| `GET /health`, `POST /auth/login`, local docs/OpenAPI | Public | Public | Public |
| `GET /auth/me`, device reads/summary/probe, `GET /alerts`, `GET /analytics/devices` | 401 | Allowed | Allowed |
| `POST /devices`, `PUT`/`DELETE /devices/{device_id}`, `PATCH /devices/{device_id}/status` | 401 | 403 | Allowed |

Login accepts `username` and `password` as JSON. With a provisioned account,
use the returned `access_token` in `Authorization: Bearer <token>`, or enter
the token in Swagger's **Authorize** dialog. Invalid credentials or tokens
return a generic `401` with `WWW-Authenticate: Bearer`; invalid login bodies
return a `422` that does not echo input.

The [React login screen](../frontend/README.md#sign-in) obtains a token and
profile before loading the dashboard and keeps them only in memory. Backend
tests provision temporary accounts in isolated SQLite files only.

## Local demo accounts

In the ignored local `.env`, set `DEMO_ADMIN_PASSWORD` and
`DEMO_VIEWER_PASSWORD` to different strong passwords, each 12 to 1024 characters.
Set them locally; do not share them in chat or commit them. Empty placeholders
are listed in `.env.example`. Existing process environment variables take
precedence over `.env` values.

From `Netpulse_NMA/`, run the seed twice:

```bash
python -m scripts.seed_users
python -m scripts.seed_users
```

The script creates active `admin` and `viewer` accounts when missing and
skips existing usernames without changing their passwords, roles, or active
status. It validates both passwords before writing and reports only counts.
It does not create or alter device or alert records. Changing a password in
`.env` does not reset an existing account.

`CORS_ORIGINS` accepts a comma-separated list of exact origins. The default
allows `http://localhost:5173` and `http://127.0.0.1:5173`. Only the methods and
request headers used by the app are allowed, and credentialed cross-origin
requests are not enabled. Use HTTPS and review login throttling, log sinks,
and secret rotation before public deployment.
The local setup uses HTTP and has no MFA, refresh tokens, per-token revocation,
password reset, or production login rate limiting. Disabling an account or
changing its stored credential invalidates its existing tokens.

## Demo device inventory

After starting the API once to create the database tables, run the following
from `Netpulse_NMA/` to add the Hands-on 5 sample inventory:

```bash
python -m scripts.seed_devices
```

The seed adds up to 15 sample devices (11 online and 4 offline). It skips a
sample when its name or IP address already exists and does not change existing
records. The devices are examples, not discovered network equipment. Sign in
to the dashboard to view them; after a browser refresh, sign in again.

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

The formatter redacts common credential fields including `password`,
`hashed_password`, `token`, `access_token`, `api_key`, `authorization`,
`secret`, and `jwt_secret_key`, matched case-insensitively. This is only a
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
- `GET /analytics/devices`: read-only SQLite device and alert aggregates.
- `GET /health`: check API health.
- `POST /auth/login`: exchange valid credentials for a bearer token.
- `GET /auth/me`: return the authenticated user's public profile.

Device IDs are UUIDs. Omit `device_id` when registering a device to generate one automatically; supplied IDs must be valid UUIDs.

### Device analytics

`GET /analytics/devices` returns `total_devices`, `online_count`, `offline_count`,
and count maps (`counts_by_type` and `counts_by_status`) for observed values.
`total_alerts` includes historical alerts for deleted devices. The three
per-device sections cover only current devices:

- `alert_counts_per_device`: every device, including those with zero alerts.
- `repeated_alert_devices`: devices with at least two alerts, highest count first.
- `latest_alerts`: one alert per device with alerts, newest first. If timestamps
  tie, the higher SQLite alert ID wins. Timestamps use UTC as in `GET /alerts`.

An empty database returns zero totals, empty maps, and empty lists. The
analytics route does not change any device or alert records.

### Demo alerts for Hands-on 7

From `Netpulse_NMA/`, run:

```bash
python -m scripts.seed_demo_alerts
python -m scripts.seed_demo_alerts          # second run should add no rows
python -m scripts.seed_demo_alerts --cleanup
```

The script checks the SQLite schema and prints the path to a verified backup
before reporting inserted, existing, or removed IDs. By default it backs up
`netpulse.db` to `~/.local/state/netpulse/backups/`. Use `--db` and `--backup-dir`
to point it at a separate demo database and backup location.

The seed adds two `[DEMO:netpulse-ho7-v1]` alerts to an existing device without
changing its status. It skips an empty inventory rather than creating devices.
Cleanup deletes only this seed's exact message-and-timestamp pairs. An offline
device alone does not imply any alert rows; the analytics counts reflect stored
alerts. A real alert newer than the demo timestamps can still be the latest.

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

## Project validation

Validated on 2026-12-07 against the existing NetPulse application (Hands-on 1-7
and 9; Hands-on 8 excluded):

- Backend: 73 tests passed using isolated test databases, with one existing
	Starlette/httpx deprecation warning.
- Frontend: `npm run build` and `npm run lint` passed.
- API: admin and viewer login succeeded; missing credentials returned 401 and
	a viewer write returned 403. Admin registration and status updates passed in
	an isolated database. The simulated probe did not change saved data.
- Browser: admin registration and status controls, viewer read-only controls,
	combined filters, logout, refresh requiring login, and a 375px layout passed.
	Browser verification of session expiry remains pending.
- Local database: 15 sample devices (11 online, 4 offline), 2 active users, and
	2 marked demo alerts at validation time; SQLite integrity check passed. Counts
	can change as devices and alerts are added.

See the [login](evidence/06-login.png), [admin](evidence/07-admin-dashboard.png),
and [viewer](evidence/08-viewer-dashboard.png) screenshots. Sample devices are
not automatically discovered network equipment.