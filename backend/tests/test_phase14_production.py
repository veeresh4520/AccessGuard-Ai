"""Phase 14 production hardening, health probe, config validation, and metrics tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings


def test_production_config_rejects_insecure_defaults():
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            jwt_secret_key="dev-only-insecure-secret-change-in-production-32chars",
            auth_cookie_secure=True,
            database_url="postgresql+psycopg://u:strongpass@db:5432/app",
            cors_allowed_origins="https://app.accessguard.example",
        )

    with pytest.raises(ValueError, match="AUTH_COOKIE_SECURE"):
        Settings(
            app_env="production",
            jwt_secret_key="A" * 40,
            auth_cookie_secure=False,
            database_url="postgresql+psycopg://u:strongpass@db:5432/app",
            cors_allowed_origins="https://app.accessguard.example",
        )

    with pytest.raises(ValueError, match="Wildcard CORS"):
        Settings(
            app_env="production",
            jwt_secret_key="A" * 40,
            auth_cookie_secure=True,
            database_url="postgresql+psycopg://u:strongpass@db:5432/app",
            cors_allowed_origins="*",
        )

    with pytest.raises(ValueError, match="Default development database password"):
        Settings(
            app_env="production",
            jwt_secret_key="A" * 40,
            auth_cookie_secure=True,
            database_url="postgresql+psycopg://u:change_me_local_dev_password@db:5432/app",
            cors_allowed_origins="https://app.accessguard.example",
        )

    # Valid hardened production settings pass
    ok = Settings(
        app_env="production",
        jwt_secret_key="Z" * 48,
        auth_cookie_secure=True,
        database_url="postgresql+psycopg://u:super_strong_pw@db:5432/app",
        cors_allowed_origins="https://app.accessguard.example",
    )
    assert ok.app_env == "production"


def test_health_probes_and_bounded_prometheus_metrics(client: TestClient, monkeypatch):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/startup").status_code == 200

    monkeypatch.setattr("app.database.session.check_database_health", lambda: (True, 1.0, "ok"))
    monkeypatch.setattr("app.database.redis_client.check_redis_health", lambda: (True, 1.0, "ok"))
    assert client.get("/health/ready").status_code == 200

    monkeypatch.setattr("app.database.redis_client.check_redis_health", lambda: (False, 1.0, "down"))
    assert client.get("/health/ready").status_code == 503

    m = client.get("/metrics")
    assert m.status_code == 200
    body = m.text
    assert "accessguard_http_requests_total" in body
    assert "accessguard_http_request_duration_seconds_sum" in body
    assert "accessguard_process_uptime_seconds" in body
    # Ensure no unbounded user/path labels leaked
    assert "user_id=" not in body
    assert "path=" not in body


def test_env_example_contains_no_live_secrets():
    env_example = Path(__file__).resolve().parents[2] / ".env.example"
    text = env_example.read_text(encoding="utf-8")
    assert "AIza" not in text
    assert "ghp_" not in text
    assert "sk-" not in text
    assert "GITHUB_INTEGRATION_ENABLED=false" in text
