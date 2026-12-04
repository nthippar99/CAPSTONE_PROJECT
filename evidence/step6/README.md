# Step 6 verification evidence

Captured on 2026-12-04 against the local FastAPI and Vite servers.

## Automated checks

```text
$ python -m pytest tests/ -q
44 passed, 1 warning in 2.99s
```

The warning is Starlette's deprecation warning about using `httpx` with
`starlette.testclient`.

```text
$ npm run build
tsc -b && vite build
17 modules transformed
built in 130ms
```

## Screenshots

- [React registration form](01-react-form.png)
- [Registered device in inventory](02-react-registration.png)
- [Final dashboard after clearing filters](03-dashboard.png)
- [Swagger registration response](04-swagger-response.png)
- [Search for Chennai](05-search.png)
- [Offline status filter](06-offline-filter.png)
- [Router type filter](07-router-filter.png)
- [Combined search, status, and type filters](08-combined-filters.png)

The React registration created `Final Verification Switch` with UUID
`8ddef423-952e-4344-8be3-09d249bfdefd`. The Swagger request created
`Swagger Final Verification` with UUID `2dc1204c-4014-42c2-afe9-49ec7a1a8cb4`.
Both are retained in the local database. The React device was visible after a
page refresh.

At capture time, the complete inventory contained 26 devices: 17 online and
9 offline. Search, offline status, router type, combined filters, and clearing
filters were verified against the live API; summary counts remained based on
the full inventory.