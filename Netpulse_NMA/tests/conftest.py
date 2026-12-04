import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from app.db import models
from app.db.database import Base, get_session
import app.main as main
from app.main import app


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
def client(sqlite_database, monkeypatch):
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