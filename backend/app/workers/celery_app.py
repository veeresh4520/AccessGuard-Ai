from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "accessguard_workers",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.workers.tasks",
        "app.workers.ingestion_tasks",
        "app.workers.intelligence_tasks",
        "app.workers.knowledge_tasks",
        "app.workers.audit_tasks",
        "app.workers.patch_tasks",
        "app.workers.verification_tasks",
        "app.workers.simulation_tasks",
        "app.workers.frontend_audit_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=settings.celery_task_time_limit,
    task_soft_time_limit=settings.celery_task_soft_time_limit,
    broker_connection_retry_on_startup=True,
    result_expires=3600,
)
