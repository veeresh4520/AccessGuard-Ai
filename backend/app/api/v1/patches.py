"""Phase 7 REST & SSE endpoints for AI-powered patch generation, diffs, versioning, and human review."""

import asyncio
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from fastapi.responses import Response, StreamingResponse
from kombu.exceptions import KombuError
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ServiceUnavailableError
from app.database.session import get_db, get_session_factory
from app.models.audit import Audit, Finding
from app.models.patch import Patch, PatchChangedFile, PatchGenerationJob, PatchReview
from app.models.user import User
from app.schemas.patch import (
    PatchChangedFileResponse,
    PatchJobResponse,
    PatchResponse,
    PatchUserReviewRequest,
)
from app.workers.patch_tasks import run_patch_job_task

router = APIRouter(tags=["Patch Generation Engine"])


def _get_finding_owned(db: Session, user: User, finding_id: uuid.UUID) -> Finding:
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise NotFoundError("Finding not found.")
    audit = db.get(Audit, finding.audit_id)
    if audit is None or audit.user_id != user.id:
        raise ForbiddenError("You do not have permission to access this finding.")
    return finding


def _get_job_owned(db: Session, user: User, job_id: uuid.UUID) -> PatchGenerationJob:
    job = db.get(PatchGenerationJob, job_id)
    if job is None:
        raise NotFoundError("Patch generation job not found.")
    if job.user_id != user.id:
        raise ForbiddenError("You do not have permission to access this patch job.")
    return job


def _get_patch_owned(db: Session, user: User, patch_id: uuid.UUID) -> Patch:
    patch = db.get(Patch, patch_id)
    if patch is None:
        raise NotFoundError("Patch not found.")
    _get_finding_owned(db, user, patch.finding_id)
    return patch


def _dispatch_patch_job(db: Session, job: PatchGenerationJob) -> None:
    try:
        res = run_patch_job_task.apply_async(args=[str(job.id)])
        job.celery_task_id = res.id
        db.commit()
    except (RedisError, KombuError, OSError) as exc:
        job.status = "failed"
        job.error_code = "broker_unavailable"
        job.error_message = "Background patch queue is currently unavailable."
        db.commit()
        raise ServiceUnavailableError("Background patch queue is currently unavailable.") from exc


@router.post("/findings/{finding_id}/patches", response_model=PatchJobResponse, status_code=status.HTTP_202_ACCEPTED)
def request_patch(
    finding_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finding = _get_finding_owned(db, current_user, finding_id)
    active = db.execute(
        select(PatchGenerationJob.id).where(
            PatchGenerationJob.finding_id == finding.id,
            PatchGenerationJob.status.in_(("queued", "running")),
        )
    ).scalar_one_or_none()
    if active is not None:
        raise ConflictError("A patch generation job is already active for this finding.")

    job = PatchGenerationJob(
        project_id=finding.project_id,
        user_id=current_user.id,
        audit_id=finding.audit_id,
        finding_id=finding.id,
        snapshot_id=finding.snapshot_id,
        status="queued",
        stage="validating_request",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    _dispatch_patch_job(db, job)
    return job


@router.get("/findings/{finding_id}/patches", response_model=list[PatchResponse])
def list_finding_patches(
    finding_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finding = _get_finding_owned(db, current_user, finding_id)
    return list(
        db.execute(
            select(Patch).where(Patch.finding_id == finding.id).order_by(Patch.version_number.desc())
        ).scalars()
    )


@router.get("/patch-jobs/{job_id}", response_model=PatchJobResponse)
def get_patch_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_job_owned(db, current_user, job_id)


@router.get("/patch-jobs/{job_id}/events")
async def stream_patch_job_events(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_job_owned(db, current_user, job_id)

    async def event_gen():
        factory = get_session_factory()
        for _ in range(180):
            with factory() as s:
                j = s.get(PatchGenerationJob, job_id)
                if j is None:
                    break
                payload = {
                    "id": str(j.id),
                    "status": j.status,
                    "stage": j.stage,
                    "revision_attempts": j.revision_attempts,
                    "total_tokens": j.total_tokens,
                }
                yield f"data: {json.dumps(payload)}\n\n"
                if j.status in {"completed", "failed", "cancelled"}:
                    break
            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/patch-jobs/{job_id}/cancel", response_model=PatchJobResponse)
def cancel_patch_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_job_owned(db, current_user, job_id)
    if job.status in {"completed", "failed", "cancelled"}:
        return job
    job.status = "cancelled"
    job.stage = "cancelled"
    job.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(job)
    return job


@router.post("/patch-jobs/{job_id}/retry", response_model=PatchJobResponse)
def retry_patch_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_job_owned(db, current_user, job_id)
    if job.status not in {"failed", "cancelled"}:
        raise ConflictError("Only failed or cancelled patch jobs can be retried.")
    if job.retry_count >= job.max_retries:
        raise ConflictError("Maximum retry attempts reached for this patch job.")
    active = db.execute(
        select(PatchGenerationJob.id).where(
            PatchGenerationJob.finding_id == job.finding_id,
            PatchGenerationJob.status.in_(("queued", "running")),
        )
    ).scalar_one_or_none()
    if active is not None:
        raise ConflictError("Another patch generation job is already active for this finding.")
    job.retry_count += 1
    job.status = "queued"
    job.stage = "validating_request"
    job.error_code = None
    job.error_message = None
    job.completed_at = None
    db.commit()
    _dispatch_patch_job(db, job)
    db.refresh(job)
    return job


@router.get("/patches/{patch_id}", response_model=PatchResponse)
def get_patch(
    patch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _get_patch_owned(db, current_user, patch_id)


@router.get("/patches/{patch_id}/files", response_model=list[PatchChangedFileResponse])
def get_patch_files(
    patch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patch = _get_patch_owned(db, current_user, patch_id)
    return list(db.execute(select(PatchChangedFile).where(PatchChangedFile.patch_id == patch.id)).scalars())


@router.get("/patches/{patch_id}/diff")
def get_patch_diff(
    patch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patch = _get_patch_owned(db, current_user, patch_id)
    return {
        "patch_id": str(patch.id),
        "version_number": patch.version_number,
        "lines_added": patch.lines_added,
        "lines_removed": patch.lines_removed,
        "unified_diff": patch.unified_diff,
    }


@router.get("/patches/{patch_id}/impact")
def get_patch_impact(
    patch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patch = _get_patch_owned(db, current_user, patch_id)
    return {"patch_id": str(patch.id), "impact": patch.impact_json}


@router.get("/patches/{patch_id}/download")
def download_patch(
    patch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patch = _get_patch_owned(db, current_user, patch_id)
    return Response(
        content=(patch.unified_diff or "").encode("utf-8"),
        media_type="text/x-patch; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="accessguard-patch-v{patch.version_number}-{patch.id}.patch"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/patches/{patch_id}/review", response_model=PatchResponse)
def review_patch(
    patch_id: uuid.UUID,
    payload: PatchUserReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """User review only updates review metadata — NEVER modifies repository or resolves finding."""
    patch = _get_patch_owned(db, current_user, patch_id)
    patch.review_status = payload.decision
    patch.reviewer_notes = payload.notes.strip()
    patch.reviewed_by_user_id = current_user.id
    patch.reviewed_at = datetime.now(timezone.utc)
    db.add(
        PatchReview(
            patch_id=patch.id,
            reviewer_type="user",
            decision=payload.decision,
            rationale=payload.notes.strip(),
        )
    )
    db.commit()
    db.refresh(patch)
    return patch


@router.post("/patches/{patch_id}/regenerate", response_model=PatchJobResponse, status_code=status.HTTP_202_ACCEPTED)
def regenerate_patch(
    patch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patch = _get_patch_owned(db, current_user, patch_id)
    return request_patch(patch.finding_id, current_user=current_user, db=db)
