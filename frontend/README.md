# NetPulse Frontend

NetPulse is a React, TypeScript, and Vite dashboard for the existing FastAPI
device inventory. The dashboard reads live records from `GET /devices`; it does
not include a client-side sample dataset.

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
Vite proxies `/devices` to `http://127.0.0.1:8000`, so the browser uses the
same-origin path and does not receive a Vite 404.

## Dashboard

On load, the dashboard requests `GET /devices` and displays:

- Total, online, and offline device counts calculated from the response.
- A device table with ID, name, type, IP address, and status.
- Loading, empty, and error states; an error state provides a retry action.

IDs are treated as strings in the UI, which supports either UUID-style or
other string identifiers without changing the backend contract. The dashboard
does not add API endpoints or modify device records.

## Checks

```bash
npm run build
npm run lint
```

## Screenshot

This full-page capture shows the live local inventory at the time it was taken.
The displayed counts and records can differ as the SQLite database changes.

![NetPulse device inventory dashboard](./netpulse-dashboard.png)