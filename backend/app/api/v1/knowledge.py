import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from kombu.exceptions import KombuError
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ServiceUnavailableError
from app.database.session import get_db, get_session_factory
from app.models.knowledge import ChunkEmbedding, CodeChunk, KnowledgeIndexingJob
from app.models.user import User
from app.retrieval.context_assembler import assemble_context
from app.schemas.knowledge import (
    KnowledgeJobResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeStatusResponse,
)
from app.services.ingestion_service import IngestionService
from app.workers.knowledge_tasks import run_knowledge_indexing_job_task

router = APIRouter(tags=["Codebase RAG & Knowledge"])


def _get_job_owned(db: Session, user: User, job_id: uuid.UUID) -> KnowledgeIndexingJob:
    job = db.get(KnowledgeIndexingJob, job_id)
    if job is None:
        raise NotFoundError("Knowledge indexing job not found.")
    if job.user_id != user.id:
        raise ForbiddenError("You do not have permission to access this knowledge job.")
    return job


def _dispatch_knowledge_job(db: Session, job: KnowledgeIndexingJob) -> None:
    try:
        res = run_knowledge_indexing_job_task.apply_async(args=[str(job.id)])
        job.celery_task_id = res.id
        db.commit()
    except (RedisError, KombuError, OSError) as exc:
        job.status = "failed"
        job.error_code = "broker_unavailable"
        job.error_message = "Background knowledge queue is currently unavailable."
        db.commit()
        raise ServiceUnavailableError("Background knowledge queue is currently unavailable.") from exc


@router.post(
    "/snapshots/{snapshot_id}/knowledge/index",
    response_model=KnowledgeJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_knowledge_indexing(
    snapshot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    settings = get_settings()

    active_job = db.execute(
        select(KnowledgeIndexingJob.id).where(
            KnowledgeIndexingJob.snapshot_id == snapshot.id,
            KnowledgeIndexingJob.status.in_(("queued", "running", "cancellation_requested")),
        )
    ).scalar_one_or_none()
    if active_job is not None:
        raise ConflictError("A knowledge indexing job is already active for this snapshot.")

    job = KnowledgeIndexingJob(
        project_id=snapshot.project_id,
        user_id=current_user.id,
        snapshot_id=snapshot.id,
        status="queued",
        stage="validating_snapshot",
        embedding_model=settings.embedding_model,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    _dispatch_knowledge_job(db, job)
    return job


@router.get("/snapshots/{snapshot_id}/knowledge/status", response_model=KnowledgeStatusResponse)
@router.get("/snapshots/{snapshot_id}/knowledge/statistics", response_model=KnowledgeStatusResponse)
def get_knowledge_status(
    snapshot_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    settings = get_settings()

    latest_job = db.execute(
        select(KnowledgeIndexingJob)
        .where(KnowledgeIndexingJob.snapshot_id == snapshot.id)
        .order_by(KnowledgeIndexingJob.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    total_chunks = int(
        db.execute(select(func.count(CodeChunk.id)).where(CodeChunk.snapshot_id == snapshot.id)).scalar_one() or 0
    )
    total_embeddings = int(
        db.execute(
            select(func.count(ChunkEmbedding.id)).where(
                ChunkEmbedding.snapshot_id == snapshot.id,
                ChunkEmbedding.embedding_model == settings.embedding_model,
                ChunkEmbedding.embedding_model_version == settings.embedding_model_version,
                ChunkEmbedding.embedding_dimension == settings.embedding_dimension,
            )
        ).scalar_one()
        or 0
    )
    return KnowledgeStatusResponse(
        snapshot_id=snapshot.id,
        latest_job=latest_job,
        active_provider=settings.embedding_provider,
        active_model=settings.embedding_model,
        embedding_dimension=settings.embedding_dimension,
        total_chunks=total_chunks,
        total_embeddings=total_embeddings,
        embeddings_generated=latest_job.embeddings_generated if latest_job else 0,
        embeddings_reused=latest_job.embeddings_reused if latest_job else 0,
        failed_chunks=latest_job.failed_chunks if latest_job else 0,
        duration_ms=latest_job.duration_ms if latest_job else None,
        ready=bool(latest_job and latest_job.status in ("completed", "partial") and total_embeddings > 0),
    )


@router.get("/knowledge/jobs/{job_id}", response_model=KnowledgeJobResponse)
def get_knowledge_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_job_owned(db, current_user, job_id)


@router.get("/knowledge/jobs/{job_id}/events")
async def stream_knowledge_events(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_job_owned(db, current_user, job_id)

    async def event_generator():
        session_factory = get_session_factory()
        for _ in range(180):
            with session_factory() as s:
                job = s.get(KnowledgeIndexingJob, job_id)
                if job is None:
                    break
                payload = {
                    "id": str(job.id),
                    "status": job.status,
                    "stage": job.stage,
                    "processed_files": job.processed_files,
                    "eligible_files": job.eligible_files,
                    "total_chunks": job.total_chunks,
                    "embeddings_generated": job.embeddings_generated,
                    "embeddings_reused": job.embeddings_reused,
                }
                yield f"data: {json.dumps(payload)}\n\n"
                if job.status in {"completed", "partial", "failed", "cancelled"}:
                    break
            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/knowledge/jobs/{job_id}/cancel", response_model=KnowledgeJobResponse)
def cancel_knowledge_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_job_owned(db, current_user, job_id)
    if job.status in {"completed", "partial", "failed", "cancelled"}:
        return job
    job.status = "cancelled" if job.status == "queued" else "cancellation_requested"
    db.commit()
    db.refresh(job)
    return job


@router.post("/knowledge/jobs/{job_id}/retry", response_model=KnowledgeJobResponse)
def retry_knowledge_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_job_owned(db, current_user, job_id)
    if job.status not in {"failed", "cancelled", "partial"}:
        raise ConflictError("Only failed, partial, or cancelled knowledge jobs can be retried.")
    if job.retry_count >= job.max_retries:
        raise ConflictError("Maximum retry attempts reached for this knowledge job.")
    job.retry_count += 1
    job.status = "queued"
    job.stage = "validating_snapshot"
    job.error_code = None
    job.error_message = None
    job.completed_at = None
    db.commit()
    _dispatch_knowledge_job(db, job)
    db.refresh(job)
    return job


@router.post("/snapshots/{snapshot_id}/knowledge/search", response_model=KnowledgeSearchResponse)
@router.post("/snapshots/{snapshot_id}/knowledge/context", response_model=KnowledgeSearchResponse)
def search_knowledge(
    snapshot_id: uuid.UUID,
    payload: KnowledgeSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    snapshot = IngestionService(db).get_snapshot_owned(current_user, snapshot_id)
    return assemble_context(
        db,
        snapshot.id,
        payload.query,
        mode=payload.mode,
        top_k=payload.top_k,
        use_graph=payload.use_graph,
        token_budget=payload.token_budget,
        language=payload.language,
    )
