# NetPulse security assessment

Scope: the Hands-on 7 FastAPI, SQLite, and React workspace. This is a review of
the checked-in application, not its production deployment or a dependency audit.
Verification: 73 pytest tests passed, with one Starlette/httpx deprecation
warning; `npm run build` passed. Tests use isolated SQLite databases.

| Area | Classification | Evidence and boundary |
| --- | --- | --- |
| Authentication | Confirmed gap addressed | [Login](Netpulse_NMA/app/routes/auth.py) verifies salted Argon2 hashes and issues signed, 30-minute JWTs. [Protected routes](Netpulse_NMA/app/auth.py) require a valid token and an active current account. Local docs, health, and login remain public. |
| Authorization | Confirmed gap addressed | [Device routes](Netpulse_NMA/app/routes/devices.py) allow authenticated reads and require the current database role `admin` for every write method. The probe is a read-only simulation: it sleeps and returns a synthesized result without network calls or writes. |
| Validation | Protected for reviewed inputs | [Device schemas](Netpulse_NMA/app/models.py) reject blank names and validate UUIDs, IPv4 addresses, types, and statuses. [Routes](Netpulse_NMA/app/routes/devices.py) bound pagination and search input; [login schema](Netpulse_NMA/app/schemas.py) bounds credentials and rejects extra fields. |
| SQL queries | Already protected in reviewed API paths | The [SQLAlchemy repository](Netpulse_NMA/app/repositories/sqlalchemy_device_repository.py) uses expression-based queries and binds request-derived values rather than interpolating them into SQL. Analytics statements have a fixed shape. |
| XSS | Already protected for reviewed React rendering | [Inventory](frontend/src/App.tsx) and [alerts](frontend/src/Analytics.tsx) render API strings as React text, not raw HTML. No HTML injection sink was found in the reviewed components. |
| Error handling | Protected for reviewed server and login errors | [Exception handlers](Netpulse_NMA/app/main.py) return fixed domain messages, a generic HTTP 500, and a generic login validation response that omits submitted input. Invalid credentials and tokens share the same 401 response. |
| Secrets | Local controls in place; deployment review required | [Configuration](Netpulse_NMA/app/config.py) loads a local or environment-provided key with no hardcoded fallback. Key provisioning and rotation still need deployment review. |
| Logging | Application controls in place; deployment review required | [Structured logs](Netpulse_NMA/app/logging_config.py) redact named top-level credential fields. [Request logging](Netpulse_NMA/app/main.py) omits bodies, headers, and query strings; [SQLAlchemy](Netpulse_NMA/app/db/database.py) hides statement parameters. Review separate server/proxy sinks before deployment. |
| CORS | Restrictive development policy; deployment review required | [CORS configuration](Netpulse_NMA/app/main.py) uses exact configured origins and a method/header allowlist. It does not replace access control. Responses also carry `nosniff`, anti-framing, and referrer-policy headers. |

Backend authorization is active. The [React auth provider](frontend/src/AuthProvider.tsx)
keeps the session in memory, and the [API client](frontend/src/api.ts) sends
bearer tokens only to same-origin API paths without following redirects.
Logout and protected 401 responses clear the session; a 403 does not. The UI
hides write controls for viewers, but FastAPI is the security boundary.
In-memory storage avoids persistence; it cannot protect a live token from a
script already running inside the app. Refresh discards the in-memory session
and requires another login. Browser checks covered login, logout, refresh after
login, and role-specific controls; session expiry remains to be checked in a
browser.
The opt-in [demo account seed](Netpulse_NMA/scripts/seed_users.py) validates
both locally configured passwords and leaves existing accounts unchanged;
its idempotency and both login profiles are tested in an isolated database.
Local admin and viewer accounts have been provisioned; both login and profile
requests succeeded, and a live viewer write returned 403. CORS preflight tests
cover both localhost and 127.0.0.1 on port 5173. The local environment file is
Git-ignored.

Local traffic uses HTTP. There is no MFA, refresh token, per-token revocation,
password reset, or production login rate limiting. Account deactivation and
credential changes invalidate existing tokens. Before public deployment,
review TLS, production logging, and signing-key rotation.
