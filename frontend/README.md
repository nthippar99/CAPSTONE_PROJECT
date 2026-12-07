# NetPulse Frontend

NetPulse is a React, TypeScript, and Vite dashboard for the existing FastAPI
device inventory. The dashboard reads live API responses and does not include a
client-side sample dataset.

## Run Locally

Start the FastAPI application from `Netpulse_NMA/` so it listens at
`http://127.0.0.1:8001`:

```bash
cd Netpulse_NMA
python -m app.config
python -m uvicorn app.main:app --reload --port 8001
```

In another terminal, start the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the terminal, usually `http://localhost:5173/`.
Vite proxies `/auth`, `/devices`, and `/analytics` to `http://127.0.0.1:8001`.
The browser uses same-origin API paths. A production site must route those
paths to FastAPI on its own origin too.

## Sign in

The login form sends `POST /auth/login` and then loads `GET /auth/me` using the
returned bearer token. The token and profile exist only in the running React
app; there are no token cookies or browser storage entries. A reload creates a
new app instance with no session, so it shows login again. Passwords are not
kept in React state or browser storage by the app.

The dashboard starts loading only after both sign-in requests succeed. Logout
clears the session, unmounts the dashboard, and aborts outstanding requests. A
protected `401` returns to login, while a `403` shows a permission error
without ending the session. NetPulse does not seed accounts automatically;
successful sign-in requires a provisioned account. See the [local demo account
instructions](../Netpulse_NMA/README.md#local-demo-accounts).
Refreshing the browser discards the JavaScript memory holding the token and
profile; it does not restore a session from a cookie or browser storage.

## Dashboard

- `GET /analytics/devices` supplies the three device totals, total alerts, the
  repeated-alert device list and counts, and the latest alert per device.
- `GET /devices` supplies the inventory and alert device names. It also supplies
  each device's type and status for the stacked bars, since the analytics
  endpoint exposes separate totals by type and status, not their cross-tabulation.
- Search and status/type filters send `search`, `status`, and `device_type`
  query parameters to `GET /devices`. They affect only the inventory table;
  Clear Filters resets all three controls without changing analytics.
- Admins can register devices with `POST /devices` and change status with
  `PATCH /devices/{device_id}/status`. Both actions reload the inventory and
  analytics. Viewers see no write controls; FastAPI enforces permissions for
  every request.
- Loading, empty, and error states are shown independently for each data source.

## Checks

```bash
npm run build
npm run lint
```

Browser checks covered login, the password visibility toggle, invalid login,
admin and viewer controls, logout, refresh after login, and a narrow layout.
Session expiry still requires a browser check. Backend tests use temporary
accounts and databases.

## Screenshot

This full-page capture shows the live local inventory at the time it was taken.
The displayed counts and records can differ as the SQLite database changes.

![NetPulse device inventory dashboard](./netpulse-dashboard.png)