from fastapi.testclient import TestClient

from app.api.v1 import system as system_api
from app.schemas.common import ComponentStatus


def test_health_endpoint(client: TestClient):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "accessguard-api"}
    assert "X-Request-ID" in res.headers


def test_request_id_echoed(client: TestClient):
    res = client.get("/api/v1/health", headers={"X-Request-ID": "trace-abc-123"})
    assert res.status_code == 200
    assert res.headers["X-Request-ID"] == "trace-abc-123"


def test_ready_endpoint_healthy(client: TestClient, monkeypatch):
    monkeypatch.setattr(system_api, "check_database_health", lambda: (True, "ok", 1.2))
    monkeypatch.setattr(system_api, "check_redis_health", lambda: (True, "ok", 0.8))

    res = client.get("/api/v1/ready")
    assert res.status_code == 200
    assert res.json() == {"status": "ready", "checks": {"database": True, "redis": True}}


def test_ready_endpoint_degraded_returns_503(client: TestClient, monkeypatch):
    monkeypatch.setattr(system_api, "check_database_health", lambda: (False, "down", None))
    monkeypatch.setattr(system_api, "check_redis_health", lambda: (True, "ok", 0.8))

    res = client.get("/api/v1/ready")
    assert res.status_code == 503
    assert res.json() == {"status": "not_ready", "checks": {"database": False, "redis": True}}


def test_system_status_is_sanitized(client: TestClient, monkeypatch):
    monkeypatch.setattr(
        system_api, "check_database_health", lambda: (True, "PostgreSQL reachable", 2.1)
    )
    monkeypatch.setattr(
        system_api, "check_redis_health", lambda: (True, "Redis reachable", 0.5)
    )
    monkeypatch.setattr(
        system_api,
        "_check_celery_worker",
        lambda: ComponentStatus(status="up", detail="1 worker(s) responding"),
    )

    res = client.get("/api/v1/system/status")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert set(body["components"].keys()) == {"api", "database", "redis", "celery_worker"}

    raw = res.text.lower()
    assert "postgresql://" not in raw
    assert "redis://" not in raw
    assert "password" not in raw
    assert "secret" not in raw


def test_validation_error_uses_consistent_envelope(client: TestClient):
    res = client.post("/api/v1/auth/register", json={"email": "not-an-email"})
    assert res.status_code == 422
    data = res.json()
    assert data["error"]["code"] == "validation_error"
    assert "request_id" in data["error"]
    assert len(data["error"]["details"]) >= 1


def test_production_settings_reject_insecure_defaults():
    import pytest
    from app.core.config import Settings

    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            jwt_secret_key="dev-only-insecure-secret-change-in-production-32chars",
            auth_cookie_secure=True,
            database_url="postgresql+psycopg://u:strongpass@db:5432/app",
        )

    with pytest.raises(ValueError, match="AUTH_COOKIE_SECURE"):
        Settings(
            app_env="production",
            jwt_secret_key="a" * 40,
            auth_cookie_secure=False,
            database_url="postgresql+psycopg://u:strongpass@db:5432/app",
        )

    with pytest.raises(ValueError, match="Default development database password"):
        Settings(
            app_env="production",
            jwt_secret_key="a" * 40,
            auth_cookie_secure=True,
            database_url="postgresql+psycopg://u:change_me_local_dev_password@db:5432/app",
        )


def test_cors_credentials_header(client: TestClient):
    res = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-credentials") == "true"
    assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"
