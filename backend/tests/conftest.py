import json
import os
import time
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Set test env BEFORE importing app settings
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-at-least-32-chars-long"
os.environ["AUTH_COOKIE_SECURE"] = "false"

from app.core.config import get_settings  # noqa: E402
from app.database.session import Base, get_db  # noqa: E402
from app.main import create_app  # noqa: E402

get_settings.cache_clear()


class FakeRedis:
    """Minimal in-memory Redis substitute for fast, isolated unit tests."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[str, float | None]] = {}

    def _evict_if_expired(self, key: str) -> None:
        entry = self._store.get(key)
        if entry is None:
            return
        _, expires_at = entry
        if expires_at is not None and time.time() >= expires_at:
            self._store.pop(key, None)

    def setex(self, key: str, ttl_seconds: int, value: str) -> bool:
        self._store[key] = (value, time.time() + ttl_seconds)
        return True

    def get(self, key: str) -> str | None:
        self._evict_if_expired(key)
        entry = self._store.get(key)
        return entry[0] if entry is not None else None

    def delete(self, key: str) -> int:
        return 1 if self._store.pop(key, None) is not None else 0


@pytest.fixture()
def test_db_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def db_session(test_db_engine) -> Generator[Session, None, None]:
    TestingSessionLocal = sessionmaker(
        bind=test_db_engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def fake_redis() -> FakeRedis:
    return FakeRedis()


def register_and_login(
    client: TestClient,
    email: str = "alice@example.com",
    username: str = "alice_dev",
    password: str = "StrongPass123",
) -> dict[str, Any]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": password},
    )
    assert reg.status_code == 201, reg.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return login.json()["user"]


def seed_task_meta(fake_redis: FakeRedis, task_id: str, owner_id: str) -> None:
    fake_redis.setex(
        f"accessguard:task_meta:{task_id}",
        3600,
        json.dumps({"task_id": task_id, "owner_id": owner_id}),
    )
