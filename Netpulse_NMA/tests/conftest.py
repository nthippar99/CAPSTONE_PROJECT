import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import models
from app.db.database import Base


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