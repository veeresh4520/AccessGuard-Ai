from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = "accessguard-api"


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, bool]


class ComponentStatus(BaseModel):
    status: Literal["up", "down", "degraded"]
    latency_ms: float | None = None
    detail: str | None = None


class SystemStatusResponse(BaseModel):
    status: Literal["healthy", "degraded"]
    timestamp: datetime
    components: dict[str, ComponentStatus]
