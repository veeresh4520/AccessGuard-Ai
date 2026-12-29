"""Phase 8 REST & SSE endpoints for sandbox capabilities and automated fix verification."""

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from kombu.exceptions import KombuError
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.exceptions import AppException, ConflictError, ForbiddenError, NotFoundError, ServiceUnavailableError
from app.database.session import get_db, get_session_factory
from app.models.audit import Audit, Finding
from app.models.patch import Patch
from app.models.user import User
from app.models.verification import (
    VerificationArtifact,
    VerificationJob,
    VerificationTestResult,
)
from app.schemas.verification import (
    VerificationJobResponse,
    VerificationStartRequest,
    VerificationTestResultResponse,
)
from app.verification.sandbox import get_sandbox_capabilities
from app.workers.verification_tasks import run_verification_job_task

router = APIRouter(tags=["Sandbox Fix Verification"])


def _get_patch_owned(db: Session, user: User, patch_id: uuid.UUID) -> Patch:
    patch = db.get(Patch, patch_id)
    if patch is None:
        raise NotFoundError("Patch not found.")
    finding = db.get(Finding, patch.finding_id)
    audit = db.get(Audit, finding.audit_id) if finding else None
    if audit is None or audit.user_id != user.id:
        raise ForbiddenError("You do not have permission to access this patch.")
    return patch


def _get_verification_owned(db: Session, user: User, verification_id: uuid.UUID) -> VerificationJob:
    job = db.get(VerificationJob, verification_id)
    if job is None:
        raise NotFoundError("Verification job not found.")
    if job.user_id != user.id:
        raise ForbiddenError("You do not have permission to access this verification job.")
    return job


def _dispatch(db: Session, job: VerificationJob) -> None:
    try:
        res = run_verification_job_task.apply_async(args=[str(job.id)])
        job.celery_task_id = res.id
        db.commit()
    except (RedisError, KombuError, OSError) as exc:
        job.status = "failed"
        job.error_code = "broker_unavailable"
        job.error_message = "Background verification queue is currently unavailable."
        db.commit()
        raise ServiceUnavailableError("Background verification queue is currently unavailable.") from exc


@router.get("/sandbox/capabilities")
def sandbox_capabilities(current_user: User = Depends(get_current_user)):
    _ = current_user
    return get_sandbox_capabilities()


@router.post("/patches/{patch_id}/verifications", response_model=VerificationJobResponse, status_code=status.HTTP_202_ACCEPTED)
def start_verification(
    patch_id: uuid.UUID,
    payload: VerificationStartRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patch = _get_patch_owned(db, current_user, patch_id)
    req = payload or VerificationStartRequest()
    if not req.authorized:
        raise AppException(
            "Explicit execution authorization (`authorized: true`) is required before running verification.",
            status_code=422,
            code="authorization_required",
        )
    active = db.execute(
        select(VerificationJob.id).where(
            VerificationJob.patch_id == patch.id,
            VerificationJob.status.in_(("queued", "running")),
        )
    ).scalar_one_or_none()
    if active is not None:
        raise ConflictError("A verification job is already active for this patch.")

    job = VerificationJob(
        project_id=patch.project_id,
        user_id=current_user.id,
        snapshot_id=patch.snapshot_id,
        finding_id=patch.finding_id,
        patch_id=patch.id,
        execution_mode=req.execution_mode,
        status="queued",
        stage="validating_request",
        verdict="inconclusive",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    _dispatch(db, job)
    return job


@router.get("/patches/{patch_id}/verifications", response_model=list[VerificationJobResponse])
def list_patch_verifications(
    patch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patch = _get_patch_owned(db, current_user, patch_id)
    return list(
        db.execute(
            select(VerificationJob)
            .where(VerificationJob.patch_id == patch.id)
            .order_by(VerificationJob.created_at.desc())
        ).scalars()
    )


@router.get("/verifications/{verification_id}", response_model=VerificationJobResponse)
def get_verification(
    verification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_verification_owned(db, current_user, verification_id)


@router.get("/verifications/{verification_id}/events")
async def stream_verification_events(
    verification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_verification_owned(db, current_user, verification_id)

    async def event_gen():
        factory = get_session_factory()
        for _ in range(180):
            with factory() as s:
                v = s.get(VerificationJob, verification_id)
                if v is None:
                    break
                payload = {"id": str(v.id), "status": v.status, "stage": v.stage, "verdict": v.verdict}
                yield f"data: {json.dumps(payload)}\n\n"
                if v.status in {"completed", "failed", "cancelled"}:
                    break
            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/verifications/{verification_id}/tests", response_model=list[VerificationTestResultResponse])
def get_verification_tests(
    verification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_verification_owned(db, current_user, verification_id)
    return list(
        db.execute(
            select(VerificationTestResult).where(VerificationTestResult.verification_id == job.id)
        ).scalars()
    )


@router.get("/verifications/{verification_id}/comparison")
def get_verification_comparison(
    verification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_verification_owned(db, current_user, verification_id)
    return {"verification_id": str(job.id), "verdict": job.verdict, "comparison": job.comparison_json}


@router.get("/verifications/{verification_id}/logs")
def get_verification_logs(
    verification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_verification_owned(db, current_user, verification_id)
    return {"verification_id": str(job.id), "logs": job.logs_sanitized}


@router.get("/verifications/{verification_id}/artifacts")
def get_verification_artifacts(
    verification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_verification_owned(db, current_user, verification_id)
    rows = list(db.execute(select(VerificationArtifact).where(VerificationArtifact.verification_id == job.id)).scalars())
    return [
        {
            "id": str(a.id),
            "artifact_type": a.artifact_type,
            "sha256_hash": a.sha256_hash,
            "size_bytes": a.size_bytes,
        }
        for a in rows
    ]


@router.post("/verifications/{verification_id}/cancel", response_model=VerificationJobResponse)
def cancel_verification(
    verification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_verification_owned(db, current_user, verification_id)
    if job.status in {"completed", "failed", "cancelled"}:
        return job
    job.status = "cancelled"
    job.stage = "cancelled"
    job.verdict = "cancelled"
    db.commit()
    db.refresh(job)
    return job


@router.post("/verifications/{verification_id}/retry", response_model=VerificationJobResponse)
def retry_verification(
    verification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_verification_owned(db, current_user, verification_id)
    if job.status not in {"failed", "cancelled"}:
        raise ConflictError("Only failed or cancelled verification jobs can be retried.")
    if job.retry_count >= job.max_retries:
        raise ConflictError("Maximum retry attempts reached.")
    active = db.execute(
        select(VerificationJob.id).where(
            VerificationJob.patch_id == job.patch_id,
            VerificationJob.status.in_(("queued", "running")),
            VerificationJob.id != job.id,
        )
    ).scalar_one_or_none()
    if active is not None:
        raise ConflictError("Another verification job is already active for this patch.")
    job.retry_count += 1
    job.status = "queued"
    job.stage = "validating_request"
    job.verdict = "inconclusive"
    job.error_code = None
    job.error_message = None
    job.completed_at = None
    db.commit()
    _dispatch(db, job)
    db.refresh(job)
    return job
