from typing import Any, Literal

from pydantic import BaseModel, Field


class DemoTaskRequest(BaseModel):
    message: str = Field(default="Hello from AccessGuard AI", min_length=1, max_length=200)
    simulate_failure: bool = False


class DemoTaskSubmitResponse(BaseModel):
    task_id: str
    status: Literal["queued"] = "queued"


class TaskStatusResponse(BaseModel):
    task_id: str
    status: Literal["queued", "running", "completed", "failed"]
    result: dict[str, Any] | None = None
    error: str | None = None
