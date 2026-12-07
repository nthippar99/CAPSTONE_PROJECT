import pytest
from sqlalchemy import select

import app.db.database as database
from app.db.models import UserRow
from app.security import verify_password
from scripts.seed_users import main


def test_seed_users_is_idempotent_and_accounts_can_log_in(
    anonymous_client, sqlite_database, monkeypatch, capsys
):
    engine, session_factory = sqlite_database
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "admin-fixture-password")
    monkeypatch.setenv("DEMO_VIEWER_PASSWORD", "viewer-fixture-password")

    main()
    assert capsys.readouterr().out.strip() == "User seed complete: inserted=2, skipped=0"
    with session_factory() as session:
        original = {user.username: (user.hashed_password, user.role, user.is_active)
                    for user in session.scalars(select(UserRow)).all()}

    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "different-fixture-password")
    main()
    assert capsys.readouterr().out.strip() == "User seed complete: inserted=0, skipped=2"
    with session_factory() as session:
        users = session.scalars(select(UserRow)).all()
        assert {user.username: (user.hashed_password, user.role, user.is_active)
                for user in users} == original
        assert verify_password("admin-fixture-password", original["admin"][0])
        assert verify_password("viewer-fixture-password", original["viewer"][0])

    for username, password in (("admin", "admin-fixture-password"),
                               ("viewer", "viewer-fixture-password")):
        response = anonymous_client.post("/auth/login", json={"username": username, "password": password})
        assert response.status_code == 200
        profile = anonymous_client.get(
            "/auth/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"},
        )
        assert profile.status_code == 200
        assert set(profile.json()) == {"id", "username", "role", "is_active", "created_at"}
        assert profile.json()["username"] == profile.json()["role"] == username
        assert profile.json()["is_active"] is True


@pytest.mark.parametrize("password", [None, "short", " " * 12, "x" * 1025])
def test_seed_users_rejects_invalid_passwords_before_writing(
    sqlite_database, monkeypatch, password
):
    engine, session_factory = sqlite_database
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "admin-fixture-password")
    monkeypatch.delenv("DEMO_VIEWER_PASSWORD", raising=False)
    if password is not None:
        monkeypatch.setenv("DEMO_VIEWER_PASSWORD", password)

    with pytest.raises(SystemExit, match="Set both demo passwords"):
        main()
    with session_factory() as session:
        assert session.scalars(select(UserRow)).all() == []