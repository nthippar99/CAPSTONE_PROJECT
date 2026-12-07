import pytest
from secrets import token_urlsafe
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from app.db import models
from app.db.database import Base, get_session
import app.main as main
from app.main import app
from app.security import create_access_token, hash_password


@pytest.fixture(autouse=True)
def isolated_signing_key(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", token_urlsafe(48))


@pytest.fixture
def sqlite_database(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test_netpulse.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine, autoflush=False, expire_on_commit=False
    )
    try:
        yield engine, session_factory
    finally:
        engine.dispose()


@pytest.fixture
def anonymous_client(sqlite_database, monkeypatch):
    engine, session_factory = sqlite_database
    monkeypatch.setattr(main, "engine", engine)

    def override_get_session():
        session = session_factory()
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides.clear()
    app.dependency_overrides[get_session] = override_get_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture(scope="session")
def test_password_hash():
    return hash_password("fixture-password")


@pytest.fixture
def client(anonymous_client, sqlite_database, test_password_hash):
    _, session_factory = sqlite_database
    with session_factory.begin() as session:
        admin = models.UserRow(username="fixture-admin", hashed_password=test_password_hash, role="admin")
        session.add(admin)
        session.flush()
        token = create_access_token(admin)
    anonymous_client.headers["Authorization"] = f"Bearer {token}"
    return anonymous_client