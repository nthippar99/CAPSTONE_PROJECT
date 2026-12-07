# Submission evidence

Captured from a fresh local server on 2026-12-02:

1. [Swagger endpoints](01-swagger-endpoints.png): six device operations.
2. [Registration](02-registration.png): `POST /devices` returned 201 for an online device.
3. [First offline update](03-offline-first.png) and [second offline update](04-offline-second.png): both returned 200 for the same device.
4. [Alerts](05-alerts.png): `GET /alerts` returned exactly one alert for that device, with a UTC timestamp.

[Login screen](06-login.png): captured from the local frontend on 2026-12-07
with both credential fields empty. The [admin dashboard](07-admin-dashboard.png)
and [viewer dashboard](08-viewer-dashboard.png) show the local demo inventory
and role-specific controls without credentials or tokens.

## Test output

Run from the project root with the project's virtual environment activated:

```text
$ python -m pytest -q
....................                                                     [100%]
=============================== warnings summary ===============================
../.venv/lib/python3.12/site-packages/fastapi/testclient.py:1
  StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
20 passed, 1 warning in 0.45s
```

## Responsibilities

- Routes expose HTTP endpoints, validate requests through models, and translate service errors into HTTP responses.
- The service coordinates device operations and creates an alert only when an existing device changes from online to offline.
- The repository stores devices and alerts in memory and provides previous and updated device states to the service.
- Events log device changes and create timestamped offline alerts through the repository.

## Troubleshooting

- Import errors: run `python -m pytest -q` from the project root; check package `__init__.py` files and the selected virtual environment.
- Server issues: inspect terminal errors and stop a previous uvicorn process if it owns the desired port, then restart the server.
- Test isolation: use a new `InMemoryDeviceRepository` in each test rather than sharing module-level state.
- HTTP 422: check the exact field names, IPv4 address format, and allowed device types and status values.