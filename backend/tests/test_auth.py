from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth.security import create_access_token, hash_password, verify_password
from app.core.config import get_settings
from app.models.user import User
from tests.conftest import register_and_login


def test_argon2id_password_hashing():
    hashed = hash_password("SecurePass123")
    assert hashed.startswith("$argon2id$")
    assert hashed != "SecurePass123"
    assert verify_password("SecurePass123", hashed) is True
    assert verify_password("WrongPass123", hashed) is False


def test_register_and_no_password_hash_exposed(client: TestClient, db_session: Session):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Alice@Example.com",
            "username": "alice_01",
            "password": "StrongPassword1",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["email"] == "alice@example.com"
    assert data["username"] == "alice_01"
    assert "password_hash" not in data
    assert "password" not in data

    user = db_session.query(User).filter_by(email="alice@example.com").one()
    assert user.password_hash.startswith("$argon2id$")


def test_register_weak_password_and_invalid_email(client: TestClient):
    weak = client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "username": "bob_01", "password": "weak"},
    )
    assert weak.status_code == 422

    bad_email = client.post(
        "/api/v1/auth/register",
        json={"email": "not-email", "username": "bob_01", "password": "StrongPassword1"},
    )
    assert bad_email.status_code == 422


def test_duplicate_registration_rejected(client: TestClient):
    register_and_login(client, email="dup@example.com", username="dup_user")
    dup_email = client.post(
        "/api/v1/auth/register",
        json={"email": "dup@example.com", "username": "other_user", "password": "StrongPassword1"},
    )
    assert dup_email.status_code == 409

    dup_username = client.post(
        "/api/v1/auth/register",
        json={"email": "other@example.com", "username": "dup_user", "password": "StrongPassword1"},
    )
    assert dup_username.status_code == 409


def test_login_sets_httponly_cookie_and_me_works(client: TestClient):
    user = register_and_login(client)
    cookie_name = get_settings().auth_cookie_name
    assert cookie_name in client.cookies

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]
    assert "password_hash" not in me.json()

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    client.cookies.clear()

    after_logout = client.get("/api/v1/auth/me")
    assert after_logout.status_code == 401


def test_login_wrong_password(client: TestClient):
    register_and_login(client, email="charlie@example.com", username="charlie")
    res = client.post(
        "/api/v1/auth/login",
        json={"email": "charlie@example.com", "password": "WrongPassword99"},
    )
    assert res.status_code == 401


def test_invalid_and_expired_jwt_rejected(client: TestClient):
    user = register_and_login(client, email="dana@example.com", username="dana_dev")
    client.cookies.clear()

    missing = client.get("/api/v1/auth/me")
    assert missing.status_code == 401

    invalid = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert invalid.status_code == 401

    import uuid

    expired_token, _ = create_access_token(
        uuid.UUID(user["id"]),
        expires_delta=timedelta(seconds=-10),
    )
    expired = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired.status_code == 401
