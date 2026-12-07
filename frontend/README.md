# NetPulse Frontend

NetPulse is a React, TypeScript, and Vite dashboard for the existing FastAPI
device inventory. The dashboard reads live API responses and does not include a
client-side sample dataset.

## Run Locally

Start the FastAPI application from `Netpulse_NMA/` so it listens at
`http://127.0.0.1:8000`:

```bash
cd Netpulse_NMA
python -m uvicorn app.main:app --reload
```

In another terminal, start the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the terminal, usually `http://localhost:5173/`.
Vite proxies `/devices` and `/analytics` to `http://127.0.0.1:8000`, so the browser uses the
same-origin path and does not receive a Vite 404.

## Dashboard

- `GET /analytics/devices` supplies the three device totals, total alerts, the
  repeated-alert device list and counts, and the latest alert per device.
- `GET /devices` supplies the inventory and alert device names. It also supplies
  each device's type and status for the stacked bars, since the analytics
  endpoint exposes separate totals by type and status, not their cross-tabulation.
- Search and status/type filters affect only the inventory table. Clear Filters
  resets all three controls without changing analytics.
- Add Device uses `POST /devices`. Successful registration reloads both API
  reads. The dashboard does not edit device status after registration.
- Loading, empty, and error states are shown independently for each data source.

## Checks

```bash
npm run build
npm run lint
```

## Screenshot

This full-page capture shows the live local inventory at the time it was taken.
The displayed counts and records can differ as the SQLite database changes.

![NetPulse device inventory dashboard](./netpulse-dashboard.png)