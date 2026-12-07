from datetime import datetime, timedelta, timezone
import io
import logging
from uuid import uuid4

import jwt
import pytest
from sqlalchemy import select

from app.config import JWT_ALGORITHM, get_jwt_secret_key
from app.db.models import UserRow
from app.security import hash_password

PASSWORD = "fixture-password"
DEVICE = {"name": "Router", "device_type": "router", "ip_address": "192.0.2.1"}


@pytest.fixture
def users(sqlite_database, test_password_hash):
    _, session_factory = sqlite_database
    with session_factory.begin() as session:
        session.add_all([
            UserRow(username="admin", hashed_password=test_password_hash, role="admin"),
            UserRow(username="viewer", hashed_password=test_password_hash, role="viewer"),
            UserRow(username="inactive", hashed_password=test_password_hash, role="viewer", is_active=False),
            UserRow(username="malformed", hashed_password="$argon2id$not-valid", role="viewer"),
        ])


def login(client, username="admin", password=PASSWORD):
    return client.post("/auth/login", json={"username": username, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def assert_unauthorized(response):
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {"detail": "Invalid credentials or token"}


def test_health_docs_and_login_are_public_and_profile_excludes_hash(anonymous_client, users):
    assert anonymous_client.get("/health").json() == {"status": "ok"}
    assert anonymous_client.get("/docs").status_code == 200
    assert anonymous_client.get("/openapi.json").status_code == 200
    response = login(anonymous_client)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert set(response.json()) == {"access_token", "token_type"}
    assert response.json()["token_type"] == "bearer"
    token = response.json()["access_token"]
    claims = jwt.decode(token, get_jwt_secret_key(), algorithms=[JWT_ALGORITHM])
    assert claims["exp"] - claims["iat"] == 1800
    assert "role" not in claims and "hashed_password" not in claims and PASSWORD not in token

    response = anonymous_client.get("/auth/me", headers=bearer(token))
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert set(response.json()) == {"id", "username", "role", "is_active", "created_at"}
    assert str(response.json()["id"]) == claims["sub"]
    assert response.json()["username"] == "admin"
    assert response.json()["role"] == "admin"


def test_invalid_login_is_generic_and_unknown_user_uses_dummy_hash(anonymous_client, users, monkeypatch):
    from app import security

    calls = []
    verify = security._password_hasher.verify

    def observe(secret, hashed):
        calls.append(hashed)
        return verify(secret, hashed)

    monkeypatch.setattr(security._password_hasher, "verify", observe)
    assert_unauthorized(login(anonymous_client, "unknown"))
    assert calls == [security._dummy_hash]
    assert_unauthorized(login(anonymous_client, "admin", "wrong"))
    assert_unauthorized(login(anonymous_client, "inactive"))
    assert_unauthorized(login(anonymous_client, "malformed"))
    assert calls[-1] == security._dummy_hash


def test_missing_expired_tampered_and_wrong_algorithm_tokens_are_rejected(anonymous_client, users):
    assert_unauthorized(anonymous_client.get("/auth/me"))
    assert_unauthorized(anonymous_client.get("/auth/me", headers={"Authorization": "Basic test"}))
    token = login(anonymous_client).json()["access_token"]
    prefix, signature = token.rsplit(".", 1)
    tampered = prefix + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
    key = get_jwt_secret_key()
    claims = jwt.decode(token, key, algorithms=[JWT_ALGORITHM])
    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {**claims, "iat": now - timedelta(hours=1), "exp": now - timedelta(minutes=1)},
        key, algorithm=JWT_ALGORITHM,
    )
    wrong_algorithm = jwt.encode(claims, key, algorithm="HS384")
    for invalid in ("not-a-jwt", tampered, expired, wrong_algorithm):
        assert_unauthorized(anonymous_client.get("/auth/me", headers=bearer(invalid)))
    for required in ("sub", "iat", "exp"):
        incomplete = jwt.encode(
            {k: v for k, v in claims.items() if k != required}, key, algorithm=JWT_ALGORITHM,
        )
        assert_unauthorized(anonymous_client.get("/auth/me", headers=bearer(incomplete)))


def test_token_is_rejected_after_deactivation_deletion_or_account_replacement(
    anonymous_client, users, sqlite_database
):
    token = login(anonymous_client, "viewer").json()["access_token"]
    _, session_factory = sqlite_database
    with session_factory.begin() as session:
        user = session.scalar(select(UserRow).where(UserRow.username == "viewer"))
        user_id = user.id
        user.is_active = False
    assert_unauthorized(anonymous_client.get("/auth/me", headers=bearer(token)))
    with session_factory.begin() as session:
        session.delete(session.get(UserRow, user_id))
    assert_unauthorized(anonymous_client.get("/auth/me", headers=bearer(token)))
    with session_factory.begin() as session:
        session.add(UserRow(
            id=user_id, username="replacement", hashed_password=hash_password(PASSWORD), role="viewer",
        ))
    assert_unauthorized(anonymous_client.get("/auth/me", headers=bearer(token)))


def test_admin_can_mutate_and_viewer_can_read_but_cannot_mutate(anonymous_client, users):
    admin = bearer(login(anonymous_client, "admin").json()["access_token"])
    viewer = bearer(login(anonymous_client, "viewer").json()["access_token"])
    created = anonymous_client.post("/devices", headers=admin, json=DEVICE)
    assert created.status_code == 201
    device_url = "/devices/" + created.json()["device_id"]
    status_url = device_url + "/status"
    assert anonymous_client.put(device_url, headers=admin, json=DEVICE).status_code == 200
    assert anonymous_client.patch(status_url, headers=admin, json={"status": "offline"}).status_code == 200

    for path in ("/devices", "/devices/summary", device_url, device_url + "/probe",
                 "/alerts", "/analytics/devices"):
        assert anonymous_client.get(path, headers=viewer).status_code == 200
        assert_unauthorized(anonymous_client.get(path))
    assert anonymous_client.get("/analytics/devices", headers=viewer).json()["total_alerts"] == 1

    for method, path, body in (
        ("POST", "/devices", DEVICE), ("PUT", device_url, DEVICE),
        ("PATCH", status_url, {"status": "online"}), ("DELETE", device_url, None),
    ):
        response = anonymous_client.request(method, path, headers=viewer, json=body)
        assert response.status_code == 403
        assert_unauthorized(anonymous_client.request(method, path, json=body))
    assert anonymous_client.delete(device_url, headers=admin).status_code == 204


def test_authorization_uses_current_database_role(anonymous_client, users, sqlite_database):
    token = login(anonymous_client).json()["access_token"]
    _, session_factory = sqlite_database
    with session_factory.begin() as session:
        user = session.scalar(select(UserRow).where(UserRow.username == "admin"))
        user.role = "viewer"
    assert anonymous_client.get("/auth/me", headers=bearer(token)).json()["role"] == "viewer"
    assert anonymous_client.post("/devices", headers=bearer(token), json=DEVICE).status_code == 403


def test_validation_does_not_echo_login_password_and_rejects_bad_device_input(anonymous_client, users):
    marker = "not-for-response"
    for body in (
        {"username": "", "password": marker},
        {"username": "admin", "password": {"value": marker}},
        {"username": "admin", "password": marker, "role": "admin"},
    ):
        response = anonymous_client.post("/auth/login", json=body)
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid login request"}
        assert marker not in response.text
    malformed = anonymous_client.post(
        "/auth/login", content='{"password":"' + marker, headers={"Content-Type": "application/json"},
    )
    assert malformed.status_code == 422 and marker not in malformed.text
    headers = bearer(login(anonymous_client).json()["access_token"])
    assert anonymous_client.post("/devices", headers=headers, json={**DEVICE, "name": "   "}).status_code == 422
    assert anonymous_client.get("/devices", headers=headers, params={"search": "a" * 101}).status_code == 422


def test_cors_allows_the_frontend_and_rejects_unlisted_origins_methods_and_headers(anonymous_client):
    allowed = {
        "Origin": "http://127.0.0.1:5173",
        "Access-Control-Request-Method": "PATCH",
        "Access-Control-Request-Headers": "authorization,content-type,x-request-id",
    }
    path = f"/devices/{uuid4()}/status"
    for origin in ("http://127.0.0.1:5173", "http://localhost:5173"):
        response = anonymous_client.options(path, headers={**allowed, "Origin": origin})
        assert response.status_code == 200
        assert response.headers["Access-Control-Allow-Origin"] == origin
        assert "access-control-allow-credentials" not in response.headers
    for key, value in (
        ("Origin", "https://unlisted.example"),
        ("Access-Control-Request-Method", "TRACE"),
        ("Access-Control-Request-Headers", "x-unlisted"),
    ):
        assert anonymous_client.options(path, headers={**allowed, key: value}).status_code == 400
    assert "access-control-allow-origin" not in anonymous_client.get(
        "/health", headers={"Origin": "https://unlisted.example"},
    ).headers


def test_security_headers_and_credential_redaction(anonymous_client, users):
    handler = logging.getLogger("app").handlers[0]
    logs = io.StringIO()
    stream = handler.setStream(logs)
    try:
        success = login(anonymous_client)
        invalid = login(anonymous_client, password="password-not-for-logs")
        unauthorized = anonymous_client.get("/devices", headers=bearer("token-not-for-logs"))
    finally:
        handler.setStream(stream)
    for response in (success, invalid, unauthorized):
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert response.headers["X-Request-ID"]
    for sensitive in (PASSWORD, success.json()["access_token"], "password-not-for-logs", "token-not-for-logs"):
        assert sensitive not in logs.getvalue()
