from datetime import datetime, timezone

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.database.redis_client import check_redis_health
from app.database.session import check_database_health
from app.schemas.common import (
    ComponentStatus,
    HealthResponse,
    ReadinessResponse,
    SystemStatusResponse,
)
from app.workers.celery_app import celery_app

router = APIRouter(tags=["System"])


def _check_celery_worker() -> ComponentStatus:
    """Fast, sanitized ping of running Celery workers."""
    try:
        replies = celery_app.control.inspect(timeout=1.0).ping()
        if replies:
            worker_count = len(replies)
            return ComponentStatus(
                status="up",
                detail=f"{worker_count} worker(s) responding",
            )
        return ComponentStatus(
            status="down",
            detail="No Celery workers responded",
        )
    except Exception:
        return ComponentStatus(
            status="down",
            detail="Celery worker check unavailable",
        )


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness check: reports whether the FastAPI process itself is running."""
    return HealthResponse(status="ok", service="accessguard-api")


@router.get("/ready", response_model=ReadinessResponse)
def ready():
    """Readiness check: verifies required runtime dependencies (DB and Redis)."""
    db_ok, _, _ = check_database_health()
    redis_ok, _, _ = check_redis_health()
    all_ready = db_ok and redis_ok

    payload = ReadinessResponse(
        status="ready" if all_ready else "not_ready",
        checks={"database": db_ok, "redis": redis_ok},
    )
    code = status.HTTP_200_OK if all_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=payload.model_dump())


@router.get("/system/status", response_model=SystemStatusResponse)
def system_status() -> SystemStatusResponse:
    """Sanitized status summary of all Phase 0 components (no secrets/URLs)."""
    db_ok, db_detail, db_latency = check_database_health()
    redis_ok, redis_detail, redis_latency = check_redis_health()
    celery_status = _check_celery_worker() if redis_ok else ComponentStatus(
        status="down",
        detail="Skipped because Redis broker is unavailable",
    )

    components = {
        "api": ComponentStatus(status="up", latency_ms=0.0, detail="FastAPI running"),
        "database": ComponentStatus(
            status="up" if db_ok else "down",
            latency_ms=db_latency,
            detail=db_detail,
        ),
        "redis": ComponentStatus(
            status="up" if redis_ok else "down",
            latency_ms=redis_latency,
            detail=redis_detail,
        ),
        "celery_worker": celery_status,
    }
    overall = (
        "healthy"
        if all(c.status == "up" for c in components.values())
        else "degraded"
    )
    return SystemStatusResponse(
        status=overall,  # type: ignore[arg-type]
        timestamp=datetime.now(timezone.utc),
        components=components,
    )
