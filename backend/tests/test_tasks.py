import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.services import task_service as task_service_mod
from app.workers.tasks import demo_echo_task
from tests.conftest import FakeRedis, register_and_login, seed_task_meta


def test_demo_task_execution_direct_success():
    result = demo_echo_task.run(message="AccessGuard phase 0", simulate_failure=False)
    assert result["original_message"] == "AccessGuard phase 0"
    assert result["character_count"] == len("AccessGuard phase 0")
    assert result["word_count"] == 3
    assert len(result["sha256_prefix"]) == 16


def test_demo_task_execution_direct_failure():
    with pytest.raises(RuntimeError, match="Simulated background task failure"):
        demo_echo_task.run(message="boom", simulate_failure=True)


def test_task_submit_and_ownership_enforcement(
    client: TestClient, fake_redis: FakeRedis, monkeypatch
):
    monkeypatch.setattr(task_service_mod, "get_redis_client", lambda: fake_redis)
    monkeypatch.setattr(
        task_service_mod.demo_echo_task,
        "apply_async",
        lambda kwargs, task_id: None,
    )
    monkeypatch.setattr(
        task_service_mod,
        "AsyncResult",
        lambda _tid, app=None: SimpleNamespace(state="PENDING", result=None),
    )

    # User A submits task
    register_and_login(client, email="taska@example.com", username="task_user_a")
    submit = client.post("/api/v1/tasks/demo", json={"message": "hello worker"})
    assert submit.status_code == 202
    task_id = submit.json()["task_id"]
    assert submit.json()["status"] == "queued"

    # User A can inspect task
    status_a = client.get(f"/api/v1/tasks/{task_id}")
    assert status_a.status_code == 200
    assert status_a.json()["status"] == "queued"

    # User B cannot inspect User A's task -> 403
    client.cookies.clear()
    register_and_login(client, email="taskb@example.com", username="task_user_b")
    forbidden = client.get(f"/api/v1/tasks/{task_id}")
    assert forbidden.status_code == 403


@pytest.mark.parametrize(
    "celery_state,expected_status",
    [
        ("PENDING", "queued"),
        ("STARTED", "running"),
        ("SUCCESS", "completed"),
        ("FAILURE", "failed"),
    ],
)
def test_task_status_mapping(
    client: TestClient,
    fake_redis: FakeRedis,
    monkeypatch,
    celery_state: str,
    expected_status: str,
):
    user = register_and_login(
        client,
        email=f"map_{celery_state.lower()}@example.com",
        username=f"map_{celery_state.lower()}",
    )
    task_id = str(uuid.uuid4())
    seed_task_meta(fake_redis, task_id, user["id"])

    monkeypatch.setattr(task_service_mod, "get_redis_client", lambda: fake_redis)
    monkeypatch.setattr(
        task_service_mod,
        "AsyncResult",
        lambda _tid, app=None: SimpleNamespace(
            state=celery_state,
            result={"ok": True} if celery_state == "SUCCESS" else None,
        ),
    )

    res = client.get(f"/api/v1/tasks/{task_id}")
    assert res.status_code == 200
    assert res.json()["status"] == expected_status


def test_task_not_found_invalid_uuid_and_unauthenticated(
    client: TestClient, fake_redis: FakeRedis, monkeypatch
):
    monkeypatch.setattr(task_service_mod, "get_redis_client", lambda: fake_redis)

    # Unauthenticated requests rejected
    assert client.post("/api/v1/tasks/demo", json={"message": "x"}).status_code == 401
    assert client.get(f"/api/v1/tasks/{uuid.uuid4()}").status_code == 401

    register_and_login(client, email="taskcheck@example.com", username="task_check")
    assert client.get(f"/api/v1/tasks/{uuid.uuid4()}").status_code == 404
    assert client.get("/api/v1/tasks/not-a-uuid").status_code == 422


def test_task_submit_when_redis_unavailable_returns_503(client: TestClient, monkeypatch):
    class DownRedis:
        def setex(self, *_args, **_kwargs):
            raise RedisConnectionError("down")

        def delete(self, *_args, **_kwargs):
            return 0

    monkeypatch.setattr(task_service_mod, "get_redis_client", lambda: DownRedis())
    register_and_login(client, email="down@example.com", username="down_user")

    res = client.post("/api/v1/tasks/demo", json={"message": "test"})
    assert res.status_code == 503
