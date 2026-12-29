"""Celery worker execution for Phase 7 patch generation jobs."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.llm.exceptions import LLMProviderNotConfiguredError
from app.llm.provider_factory import create_llm_provider
from app.models.audit import Finding
from app.models.ingestion import RepositorySnapshot
from app.models.patch import (
    Patch,
    PatchChangedFile,
    PatchEdit,
    PatchGenerationJob,
    PatchReview,
)
from app.patches.workflow import build_patch_graph
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _resolve_snapshot_root(storage_root: str, storage_ref: str | None) -> Path | None:
    if not storage_ref:
        return None
    root = Path(storage_root).resolve()
    cand = (root / storage_ref).resolve()
    try:
        cand.relative_to(root)
    except ValueError:
        return None
    return cand if cand.is_dir() else None


def execute_patch_job(db: Session, job_id: uuid.UUID, *, provider_override=None) -> PatchGenerationJob | None:
    settings = get_settings()
    claimed = db.execute(
        update(PatchGenerationJob)
        .where(PatchGenerationJob.id == job_id, PatchGenerationJob.status == "queued")
        .values(status="running", stage="retrieving_context", started_at=_utc_now())
    )
    db.commit()
    if claimed.rowcount == 0:
        return db.get(PatchGenerationJob, job_id)

    job = db.get(PatchGenerationJob, job_id)
    if job is None:
        return None

    t0 = time.perf_counter()
    finding = db.get(Finding, job.finding_id)
    snapshot = db.get(RepositorySnapshot, job.snapshot_id)
    snap_root = _resolve_snapshot_root(settings.storage_root, snapshot.storage_ref if snapshot else None)
    if not finding or not snapshot or not snap_root:
        job.status = "failed"
        job.error_code = "snapshot_unavailable"
        job.error_message = "Finding or immutable snapshot storage is unavailable."
        job.completed_at = _utc_now()
        db.commit()
        return job

    provider = provider_override
    if provider is None:
        try:
            provider = create_llm_provider(settings)
        except LLMProviderNotConfiguredError:
            provider = None

    job.llm_provider = provider.provider_name if provider else "disabled"
    job.llm_model = provider.model_name if provider else None
    job.stage = "running_langgraph"
    db.commit()

    def _is_cancelled() -> bool:
        st = db.execute(select(PatchGenerationJob.status).where(PatchGenerationJob.id == job.id)).scalar_one_or_none()
        return st == "cancelled"

    try:
        graph = build_patch_graph(
            db=db,
            finding=finding,
            snapshot_root=snap_root,
            provider=provider,
            max_revisions=job.max_revisions,
            is_cancelled=_is_cancelled,
        )
        final = graph.invoke({"finding_id": str(finding.id), "snapshot_id": str(snapshot.id)})

        if final.get("cancelled") or _is_cancelled():
            job.status = "cancelled"
            job.stage = "cancelled"
            job.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            job.completed_at = _utc_now()
            db.commit()
            return job

        # Allocate strictly increasing version number for this finding
        max_ver = int(
            db.execute(select(func.max(Patch.version_number)).where(Patch.finding_id == finding.id)).scalar_one() or 0
        )
        prev_patch = db.execute(
            select(Patch.id).where(Patch.finding_id == finding.id).order_by(Patch.version_number.desc()).limit(1)
        ).scalar_one_or_none()

        val_status = str(final.get("status") or "validation_failed")
        if val_status == "revision_required":
            val_status = "validation_failed"

        patch = Patch(
            patch_job_id=job.id,
            finding_id=finding.id,
            project_id=job.project_id,
            snapshot_id=job.snapshot_id,
            version_number=max_ver + 1,
            parent_patch_id=prev_patch,
            validation_status=val_status,
            review_status="pending",
            runtime_verification_status="not_executed",
            root_cause=(final.get("plan") or {}).get("root_cause") or finding.root_cause,
            repair_strategy=(final.get("plan") or {}).get("repair_strategy") or finding.suggested_fix,
            plan_json=final.get("plan") or {},
            unified_diff=final.get("unified_diff") or "",
            files_changed_count=len(final.get("changed_files_meta") or []),
            lines_added=int(final.get("lines_added") or 0),
            lines_removed=int(final.get("lines_removed") or 0),
            static_validation_json={
                "valid": bool(final.get("validation_valid")),
                "errors": final.get("validation_errors") or [],
                "git_apply_status": final.get("git_apply_status") or "skipped",
                "git_apply_message": final.get("git_apply_message") or "",
            },
            critic_review_json=final.get("critic") or {},
            impact_json=final.get("impact") or {},
            suggested_tests=final.get("suggested_tests") or [],
            llm_provider=job.llm_provider,
            llm_model=job.llm_model,
            prompt_version="v1",
            token_usage_json={"total_tokens": int(final.get("total_tokens") or 0)},
        )
        db.add(patch)
        db.flush()

        for idx, er in enumerate(final.get("edit_results") or []):
            db.add(
                PatchEdit(
                    patch_id=patch.id,
                    edit_order=idx,
                    file_path=er.get("file_path") or "",
                    expected_file_hash=er.get("expected_file_hash") or "",
                    start_line=int(er.get("start_line") or 1),
                    end_line=int(er.get("end_line") or 1),
                    expected_original_text=er.get("expected_original_text") or "",
                    replacement_text=er.get("replacement_text") or "",
                    change_reason=er.get("change_reason") or "",
                    validation_status=er.get("validation_status") or "valid",
                    validation_reason=er.get("validation_reason") or "",
                )
            )

        for cf in final.get("changed_files_meta") or []:
            db.add(
                PatchChangedFile(
                    patch_id=patch.id,
                    file_path=cf["file_path"],
                    original_hash=cf["original_hash"],
                    candidate_hash=cf["candidate_hash"],
                    lines_added=cf["lines_added"],
                    lines_removed=cf["lines_removed"],
                    syntax_check_status=cf["syntax_check_status"],
                    syntax_errors_before=cf["syntax_errors_before"],
                    syntax_errors_after=cf["syntax_errors_after"],
                )
            )

        if final.get("critic"):
            db.add(
                PatchReview(
                    patch_id=patch.id,
                    reviewer_type="critic_agent",
                    decision=str(final["critic"].get("decision") or "accepted"),
                    rationale=str(final["critic"].get("rationale") or ""),
                    observations_json=final["critic"].get("observations") or [],
                )
            )

        job.status = "completed"
        job.stage = "completed"
        job.revision_attempts = int(final.get("revision") or 0)
        job.total_tokens = int(final.get("total_tokens") or 0)
        job.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        job.completed_at = _utc_now()
        db.commit()
        return job

    except SoftTimeLimitExceeded:
        db.rollback()
        j = db.get(PatchGenerationJob, job_id)
        if j:
            j.status = "failed"
            j.error_code = "patch_timeout"
            j.error_message = "Patch generation exceeded time limit."
            j.completed_at = _utc_now()
            db.commit()
        return j
    except Exception as exc:
        logger.exception("Patch job failed: job_id=%s", job_id)
        db.rollback()
        j = db.get(PatchGenerationJob, job_id)
        if j:
            j.status = "failed"
            j.error_code = "patch_generation_error"
            j.error_message = f"Patch generation failed: {type(exc).__name__}"
            j.completed_at = _utc_now()
            db.commit()
        return j


@celery_app.task(
    name="app.workers.patch_tasks.run_patch_job",
    soft_time_limit=180,
    time_limit=210,
)
def run_patch_job_task(job_id_str: str) -> dict:
    factory = get_session_factory()
    with factory() as db:
        job = execute_patch_job(db, uuid.UUID(job_id_str))
        return {"job_id": job_id_str, "status": job.status if job else "missing"}
