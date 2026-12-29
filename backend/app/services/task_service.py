import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import redis
from celery.result import AsyncResult
from kombu.exceptions import KombuError
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.database.redis_client import get_redis_client
from app.models.user import User
from app.schemas.task import DemoTaskRequest, TaskStatusResponse
from app.workers.celery_app import celery_app
from app.workers.tasks import demo_echo_task

logger = logging.getLogger("accessguard.tasks")

TASK_META_PREFIX = "accessguard:task_meta:"

_STATE_MAP: dict[str, str] = {
    "PENDING": "queued",
    "RECEIVED": "queued",
    "STARTED": "running",
    "RETRY": "running",
    "SUCCESS": "completed",
    "FAILURE": "failed",
    "REVOKED": "failed",
}


class TaskService:
    def __init__(self, redis_client: redis.Redis | None = None) -> None:
        self.settings = get_settings()
        self.redis = redis_client

    def _get_redis(self) -> redis.Redis:
        return self.redis if self.redis is not None else get_redis_client()

    def _meta_key(self, task_id: str) -> str:
        return f"{TASK_META_PREFIX}{task_id}"

    def submit_demo_task(self, user: User, payload: DemoTaskRequest) -> str:
        task_id = str(uuid.uuid4())
        meta = {
            "task_id": task_id,
            "owner_id": str(user.id),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        r: redis.Redis | None = None
        try:
            r = self._get_redis()
            # Store ownership metadata BEFORE publishing so fast workers never race the lookup.
            r.setex(
                self._meta_key(task_id),
                self.settings.task_metadata_ttl_seconds,
                json.dumps(meta),
            )
            demo_echo_task.apply_async(
                kwargs={
                    "message": payload.message,
                    "simulate_failure": payload.simulate_failure,
                },
                task_id=task_id,
            )
            return task_id
        except (RedisError, KombuError, OSError) as exc:
            logger.warning("Failed to submit demo task: %s", type(exc).__name__)
            if r is not None:
                try:
                    r.delete(self._meta_key(task_id))
                except Exception:
                    pass
            raise ServiceUnavailableError(
                "Background task queue is currently unavailable."
            ) from exc

    def get_task_status(self, user: User, task_id: str) -> TaskStatusResponse:
        try:
            r = self._get_redis()
            raw_meta = r.get(self._meta_key(task_id))
        except (RedisError, OSError) as exc:
            logger.warning("Failed to read task metadata: %s", type(exc).__name__)
            raise ServiceUnavailableError(
                "Task status store is currently unavailable."
            ) from exc

        if raw_meta is None:
            raise NotFoundError("Task not found or expired.")

        try:
            meta: dict[str, Any] = json.loads(raw_meta)
        except json.JSONDecodeError as exc:
            raise ServiceUnavailableError("Task metadata could not be read.") from exc

        if meta.get("owner_id") != str(user.id):
            raise ForbiddenError("You do not have permission to view this task.")

        try:
            async_result = AsyncResult(task_id, app=celery_app)
            raw_state = async_result.state
            mapped_status = _STATE_MAP.get(raw_state, "queued")

            if mapped_status == "completed":
                result_value = async_result.result
                return TaskStatusResponse(
                    task_id=task_id,
                    status="completed",
                    result=result_value if isinstance(result_value, dict) else {"value": result_value},
                )
            if mapped_status == "failed":
                return TaskStatusResponse(
                    task_id=task_id,
                    status="failed",
                    error="Background task failed during execution.",
                )
            return TaskStatusResponse(
                task_id=task_id,
                status=mapped_status,  # type: ignore[arg-type]
            )
        except (RedisError, KombuError, OSError, ValueError) as exc:
            logger.warning("Failed to inspect Celery result: %s", type(exc).__name__)
            raise ServiceUnavailableError(
                "Background task result backend is currently unavailable."
            ) from exc
