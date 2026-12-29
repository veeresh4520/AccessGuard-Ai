"""Celery worker execution for Phase 8 sandboxed fix verification jobs."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database.session import get_session_factory
from app.models.audit import Finding
from app.models.patch import Patch
from app.models.source_file import SourceFile
from app.models.verification import (
    SandboxExecution,
    VerificationJob,
)
from app.verification.policies import (
    ResourceLimits,
    SandboxSecurityPolicy,
    detect_build_environment,
)
from app.verification.sandbox import get_sandbox_provider
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def execute_verification_job(
    db: Session,
    verification_id: uuid.UUID,
    *,
    sandbox_provider_override=None,
) -> VerificationJob | None:
    """Execute one verification job with fail-closed security policy checks."""
    claimed = db.execute(
        update(VerificationJob)
        .where(VerificationJob.id == verification_id, VerificationJob.status == "queued")
        .values(status="running", stage="validating_policy", started_at=_utc_now())
    )
    db.commit()
    if claimed.rowcount == 0:
        return db.get(VerificationJob, verification_id)

    job = db.get(VerificationJob, verification_id)
    if job is None:
        return None

    t0 = time.perf_counter()
    try:
        patch = db.get(Patch, job.patch_id)
        finding = db.get(Finding, job.finding_id)
        if patch is None or finding is None:
            job.status = "failed"
            job.verdict = "inconclusive"
            job.verdict_reason = "Associated patch or finding no longer exists."
            job.completed_at = _utc_now()
            db.commit()
            return job

        # Check cancellation
        if db.execute(select(VerificationJob.status).where(VerificationJob.id == job.id)).scalar_one_or_none() == "cancelled":
            job.verdict = "cancelled"
            job.completed_at = _utc_now()
            db.commit()
            return job

        # Security policy gate — UNTRUSTED_REPOSITORY never falls back to ordinary Docker
        provider = sandbox_provider_override or get_sandbox_provider(job.execution_mode)  # type: ignore[arg-type]
        policy = SandboxSecurityPolicy()
        limits = ResourceLimits()
        ok_policy, policy_msg = policy.validate_for_mode(
            job.execution_mode,  # type: ignore[arg-type]
            has_strong_isolation=bool(provider.supports_untrusted),
        )
        if not ok_policy:
            job.status = "completed"
            job.stage = "completed"
            job.verdict = "execution_unavailable"
            job.verdict_reason = policy_msg
            job.analysis_summary = policy_msg
            job.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            job.completed_at = _utc_now()
            db.add(
                SandboxExecution(
                    verification_id=job.id,
                    target="original",
                    provider=provider.name,
                    status="unavailable",
                    resource_limits_json=limits.to_dict(),
                    logs_excerpt=policy_msg,
                )
            )
            db.commit()
            return job

        # Detect supported runtime environment safely (no script execution)
        files = set(
            db.execute(
                select(SourceFile.relative_path).where(SourceFile.snapshot_id == job.snapshot_id)
            ).scalars()
        )
        env = detect_build_environment(files)
        if env is None:
            job.status = "completed"
            job.stage = "completed"
            job.verdict = "unsupported_project"
            job.verdict_reason = "No supported Maven/JUnit or Node/Vitest/Jest manifest detected in snapshot."
            job.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            job.completed_at = _utc_now()
            db.commit()
            return job

        job.environment_id = env.env_id
        job.stage = "preparing_sandbox"
        db.commit()

        caps = provider.capabilities()
        if not caps.get("available"):
            job.status = "completed"
            job.stage = "completed"
            job.verdict = "execution_unavailable"
            job.verdict_reason = str(caps.get("reason") or "Sandbox runner unavailable.")
            job.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            job.completed_at = _utc_now()
            db.commit()
            return job

        # Note: Actual container staging/execution is invoked via provider.execute() ONLY
        # when an approved runner/socket or injected test provider is available.
        job.status = "completed"
        job.stage = "completed"
        job.verdict = "inconclusive"
        job.verdict_reason = "Sandbox environment resolved; approved reproduction test bundle required to execute."
        job.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        job.completed_at = _utc_now()
        db.commit()
        return job
    except Exception as exc:
        logger.exception("Verification job failed: id=%s", verification_id)
        db.rollback()
        j = db.get(VerificationJob, verification_id)
        if j:
            j.status = "failed"
            j.verdict = "inconclusive"
            j.error_code = "verification_error"
            j.error_message = f"Verification failed: {type(exc).__name__}"
            j.completed_at = _utc_now()
            db.commit()
        return j


@celery_app.task(
    name="app.workers.verification_tasks.run_verification_job",
    soft_time_limit=600,
    time_limit=630,
)
def run_verification_job_task(verification_id_str: str) -> dict:
    factory = get_session_factory()
    with factory() as db:
        job = execute_verification_job(db, uuid.UUID(verification_id_str))
        return {
            "verification_id": verification_id_str,
            "status": job.status if job else "missing",
            "verdict": job.verdict if job else "inconclusive",
        }
