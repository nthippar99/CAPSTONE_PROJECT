from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import main
from app.db.models import AlertRow, DeviceRow, UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse


def test_startup_adds_empty_users_table_without_touching_existing_rows(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'existing.db'}")
    monkeypatch.setattr(main, "engine", engine)
    device_id = UUID(int=1)
    try:
        DeviceRow.__table__.create(engine)
        AlertRow.__table__.create(engine)
        with Session(engine) as session, session.begin():
            session.add(DeviceRow(
                device_id=device_id, name="Router", device_type="router",
                ip_address="192.0.2.1", status="offline",
            ))
            session.add(AlertRow(
                device_id=device_id, message="Existing alert",
                timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            ))

        with TestClient(main.app):
            assert set(inspect(engine).get_table_names()) == {"devices", "alerts", "users"}

        with Session(engine) as session:
            assert session.scalar(select(func.count()).select_from(UserRow)) == 0
            device = session.get_one(DeviceRow, device_id)
            alert = session.scalars(select(AlertRow)).one()
            assert (device.name, device.status) == ("Router", "offline")
            assert (alert.device_id, alert.message) == (device_id, "Existing alert")
    finally:
        engine.dispose()


def test_username_has_a_unique_index(sqlite_database):
    engine, session_factory = sqlite_database
    indexes = inspect(engine).get_indexes("users")
    assert any(index["column_names"] == ["username"] and index["unique"] for index in indexes)
    with session_factory.begin() as session:
        session.add(UserRow(username="operator", hashed_password="fixture-hash", role="admin"))
    with pytest.raises(IntegrityError, match="UNIQUE constraint failed: users.username"):
        with session_factory.begin() as session:
            session.add(UserRow(username="operator", hashed_password="other-fixture-hash", role="viewer"))


def test_database_rejects_unsupported_roles(sqlite_database):
    _, session_factory = sqlite_database
    with pytest.raises(IntegrityError, match="ck_users_role"):
        with session_factory.begin() as session:
            session.add(UserRow(username="operator", hashed_password="fixture-hash", role="owner"))


def test_created_at_is_stored_and_returned_in_utc(sqlite_database):
    _, session_factory = sqlite_database
    offset = timezone(timedelta(hours=2))
    with session_factory.begin() as session:
        session.add_all([
            UserRow(username="default", hashed_password="fixture-hash", role="viewer"),
            UserRow(
                username="explicit", hashed_password="fixture-hash", role="admin",
                created_at=datetime(2026, 1, 1, 13, tzinfo=offset),
            ),
        ])
    with session_factory() as session:
        default, explicit = session.scalars(select(UserRow).order_by(UserRow.username)).all()
        assert default.created_at.tzinfo is timezone.utc
        assert abs(datetime.now(timezone.utc) - default.created_at) < timedelta(minutes=1)
        assert default.is_active is True
        assert explicit.created_at.tzinfo is timezone.utc
        assert explicit.created_at == datetime(2026, 1, 1, 11, tzinfo=timezone.utc)


def test_user_response_serializes_only_public_fields(sqlite_database):
    _, session_factory = sqlite_database
    with session_factory.begin() as session:
        row = UserRow(username="operator", hashed_password="never-serialize-this", role="viewer")
        session.add(row)
        session.flush()
        response = UserResponse.model_validate(row)

    public_fields = {"id", "username", "role", "is_active", "created_at"}
    assert set(response.model_dump(mode="json")) == public_fields
    assert set(UserResponse.model_json_schema()["properties"]) == public_fields
    assert "never-serialize-this" not in response.model_dump_json()


def test_login_request_masks_password_and_token_response_exposes_only_token_fields():
    request = LoginRequest(username="operator", password="  example-password  ")
    assert request.password.get_secret_value() == "  example-password  "
    assert "example-password" not in repr(request)
    assert "example-password" not in request.model_dump_json()
    assert LoginRequest.model_json_schema()["properties"]["password"]["writeOnly"] is True
    with pytest.raises(ValidationError):
        LoginRequest.model_validate({"username": "operator", "password": ""})
    with pytest.raises(ValidationError):
        LoginRequest.model_validate({
            "username": "operator", "password": "example", "role": "admin",
        })

    token = TokenResponse(access_token="example-token")
    assert token.model_dump() == {"access_token": "example-token", "token_type": "bearer"}
    assert "example-token" not in repr(token)
