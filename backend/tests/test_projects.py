import uuid

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.project import Project
from tests.conftest import register_and_login


def test_projects_crud_and_ownership_isolation(client: TestClient):
    # User A
    register_and_login(client, email="a@example.com", username="user_a")
    create_a = client.post(
        "/api/v1/projects",
        json={"name": "Payments Service", "description": "Spring Boot API"},
    )
    assert create_a.status_code == 201
    proj_a = create_a.json()

    # Duplicate name for same user -> 409
    dup_a = client.post("/api/v1/projects", json={"name": "Payments Service"})
    assert dup_a.status_code == 409

    list_a = client.get("/api/v1/projects")
    assert list_a.status_code == 200
    assert len(list_a.json()) == 1

    get_a = client.get(f"/api/v1/projects/{proj_a['id']}")
    assert get_a.status_code == 200
    assert get_a.json()["name"] == "Payments Service"

    # Switch to User B
    client.cookies.clear()
    register_and_login(client, email="b@example.com", username="user_b")

    # User B can use the same project name
    create_b = client.post("/api/v1/projects", json={"name": "Payments Service"})
    assert create_b.status_code == 201

    # User B only sees their own project
    list_b = client.get("/api/v1/projects")
    assert len(list_b.json()) == 1
    assert list_b.json()[0]["id"] != proj_a["id"]

    # User B cannot access User A's project -> 403
    forbidden = client.get(f"/api/v1/projects/{proj_a['id']}")
    assert forbidden.status_code == 403


def test_project_not_found_and_invalid_id(client: TestClient):
    register_and_login(client, email="owner@example.com", username="owner_u")

    missing = client.get(f"/api/v1/projects/{uuid.uuid4()}")
    assert missing.status_code == 404

    invalid = client.get("/api/v1/projects/not-a-uuid")
    assert invalid.status_code == 422


def test_project_foreign_key_constraint_and_rollback(db_session: Session):
    orphan = Project(user_id=uuid.uuid4(), name="Orphan Project")
    db_session.add(orphan)
    try:
        db_session.commit()
        assert False, "Expected IntegrityError for invalid user_id foreign key"
    except IntegrityError:
        db_session.rollback()
    assert db_session.query(Project).count() == 0
