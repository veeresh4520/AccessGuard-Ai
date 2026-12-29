from contextlib import asynccontextmanager
import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.metrics import metrics_registry
from app.core.middleware import RequestIDMiddleware

logger = logging.getLogger("accessguard.startup")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "Starting %s (env=%s)",
        settings.app_name,
        settings.app_env,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=f"{settings.app_name} API",
        description="Backend API for AccessGuard AI — Modular Monolith.",
        version="1.0.0",
        docs_url=None if settings.app_env == "production" else "/docs",
        redoc_url=None if settings.app_env == "production" else "/redoc",
        openapi_url=None if settings.app_env == "production" else "/openapi.json",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def _collect_metrics(request: Request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        if request.url.path != "/metrics":
            metrics_registry.record_http(request.method, response.status_code, time.perf_counter() - t0)
        return response

    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    register_exception_handlers(app)

    @app.get("/health/live", tags=["health"])
    def health_live():
        return {"status": "alive"}

    @app.get("/health/startup", tags=["health"])
    def health_startup():
        return {"status": "started", "env": settings.app_env}

    @app.get("/health/ready", tags=["health"])
    def health_ready():
        from app.database.redis_client import check_redis_health
        from app.database.session import check_database_health

        db_ok, _, _ = check_database_health()
        redis_ok, _, _ = check_redis_health()
        if db_ok and redis_ok:
            return {"status": "ready", "database": True, "redis": True}
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": db_ok, "redis": redis_ok},
        )

    @app.get("/metrics", tags=["observability"], include_in_schema=False)
    def prometheus_metrics():
        return PlainTextResponse(metrics_registry.render_prometheus(), media_type="text/plain; version=0.0.4")

    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    return app


app = create_app()
