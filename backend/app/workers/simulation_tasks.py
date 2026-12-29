"""Celery background worker execution for Phase 9 failure simulations."""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.database.session import get_session_factory
from app.models.simulation import (
    FaultInjectionEvent,
    InvariantResult,
    RecoveryResult,
    SimulationArtifact,
    SimulationJob,
    SimulationMetric,
)
from app.simulation.orchestration.graph import build_simulation_graph
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_cancelled(db: Session, simulation_id: uuid.UUID) -> bool:
    st = db.execute(select(SimulationJob.status).where(SimulationJob.id == simulation_id)).scalar_one_or_none()
    return st in {"cancellation_requested", "cancelled"}


def execute_simulation_job(db: Session, simulation_id: uuid.UUID) -> SimulationJob | None:
    """Execute one simulation job atomically via LangGraph with guaranteed cleanup."""
    claimed = db.execute(
        update(SimulationJob)
        .where(SimulationJob.id == simulation_id, SimulationJob.status == "queued")
        .values(status="running", stage="validating_policy", started_at=_utc_now())
    )
    db.commit()
    if claimed.rowcount == 0:
        return db.get(SimulationJob, simulation_id)

    job = db.get(SimulationJob, simulation_id)
    if job is None:
        return None

    # Clean previous attempt artifacts on retry
    if job.retry_count > 0:
        for model in (FaultInjectionEvent, SimulationMetric, InvariantResult, RecoveryResult, SimulationArtifact):
            db.execute(delete(model).where(model.simulation_id == job.id))
        db.commit()

    t0 = time.perf_counter()

    def _on_stage(stage: str, _meta: dict) -> None:
        db.execute(
            update(SimulationJob)
            .where(
                SimulationJob.id == job.id,
                SimulationJob.status.notin_(("cancellation_requested", "cancelled")),
            )
            .values(stage=stage)
        )
        db.commit()

    try:
        graph = build_simulation_graph(
            is_cancelled=lambda: _is_cancelled(db, job.id),
            on_stage=_on_stage,
        )
        final_state = graph.invoke({"request": job.config_json})

        # Persist fault event
        fe = final_state.get("fault_event") or {}
        if fe:
            db.add(
                FaultInjectionEvent(
                    simulation_id=job.id,
                    scenario_type=fe.get("scenario_type", job.scenario_type),
                    target_identifier=fe.get("target_identifier", job.target_identifier),
                    mechanism=fe.get("mechanism", "controlled_fixture_injector"),
                    parameters_json=fe.get("parameters") or {},
                    activated_at=fe.get("activated_at"),
                    deactivated_at=fe.get("deactivated_at"),
                    duration_ms=fe.get("duration_ms"),
                    cleaned_up=bool(final_state.get("cleaned_up", True)),
                )
            )

        # Persist phase metrics
        for key in ("baseline_metrics", "fault_metrics", "recovery_metrics"):
            m = final_state.get(key)
            if not m:
                continue
            db.add(
                SimulationMetric(
                    simulation_id=job.id,
                    phase=m["phase"],
                    request_count=m["request_count"],
                    success_count=m["success_count"],
                    failure_count=m["failure_count"],
                    status_codes_json=m["status_codes"],
                    error_rate=m["error_rate"],
                    avg_latency_ms=m["avg_latency_ms"],
                    median_latency_ms=m["median_latency_ms"],
                    p95_latency_ms=m["p95_latency_ms"],
                    p99_latency_ms=m["p99_latency_ms"],
                    retry_count=m["retry_count"],
                    duplicate_operations=m["duplicate_operations"],
                    sample_size=m["sample_size"],
                    tail_latency_reliable=m["tail_latency_reliable"],
                    measurement_source=m["measurement_source"],
                )
            )

        # Persist invariant results
        for inv in final_state.get("invariant_results") or []:
            db.add(
                InvariantResult(
                    simulation_id=job.id,
                    invariant_id=inv["invariant_id"],
                    name=inv["name"],
                    status=inv["status"],
                    expected_json={"value": inv.get("expected")},
                    actual_json={"value": inv.get("actual")},
                    evidence=inv.get("evidence", ""),
                    message=inv.get("message", ""),
                )
            )

        # Persist recovery result
        rec = final_state.get("recovery_result")
        if rec:
            db.add(
                RecoveryResult(
                    simulation_id=job.id,
                    fault_removed=bool(rec.get("fault_removed")),
                    health_restored=bool(rec.get("health_restored")),
                    invariants_restored=bool(rec.get("invariants_restored")),
                    recovery_mode=rec.get("recovery_mode", "not_tested"),
                    recovery_duration_ms=rec.get("recovery_duration_ms"),
                    residual_issues_json=rec.get("residual_issues") or [],
                )
            )

        # Persist deterministic report artifact hash (after checking final cancellation state)
        was_cancelled = _is_cancelled(db, job.id)
        verdict = "cancelled" if was_cancelled else final_state.get("verdict", "inconclusive")
        verdict_reason = (
            "Experiment was cancelled and active faults were deactivated."
            if was_cancelled
            else final_state.get("verdict_reason", "")
        )
        summary_payload = json.dumps(
            {
                "simulation_id": str(job.id),
                "scenario_type": job.scenario_type,
                "verdict": verdict,
                "verdict_reason": verdict_reason,
                "policy_version": job.policy_version,
            },
            sort_keys=True,
        ).encode("utf-8")
        db.add(
            SimulationArtifact(
                simulation_id=job.id,
                artifact_type="simulation_report_summary",
                sha256_hash=hashlib.sha256(summary_payload).hexdigest(),
                size_bytes=len(summary_payload),
                metadata_json={"verdict": verdict, "cleaned_up": bool(final_state.get("cleaned_up", True))},
            )
        )

        job.verdict = verdict
        job.verdict_reason = verdict_reason
        job.analysis_json = final_state.get("analysis") or {}
        job.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        job.completed_at = _utc_now()
        if verdict == "cancelled" or was_cancelled:
            job.status = "cancelled"
            job.stage = "cancelled"
        elif verdict in {"security_policy_blocked", "execution_unavailable", "unsupported"}:
            job.status = "blocked"
            job.stage = verdict
        else:
            job.status = "completed"
            job.stage = "completed"
        db.commit()
        return job

    except Exception as exc:
        logger.exception("Simulation job failed: id=%s", simulation_id)
        db.rollback()
        j = db.get(SimulationJob, simulation_id)
        if j:
            j.status = "failed"
            j.stage = "failed"
            j.verdict = "inconclusive"
            j.error_code = "simulation_execution_error"
            j.error_message = f"Simulation failed unexpectedly: {type(exc).__name__}"
            j.completed_at = _utc_now()
            db.commit()
        return j


@celery_app.task(
    name="app.workers.simulation_tasks.run_simulation_job",
    soft_time_limit=180,
    time_limit=210,
)
def run_simulation_job_task(simulation_id_str: str) -> dict:
    session_factory = get_session_factory()
    with session_factory() as db:
        job = execute_simulation_job(db, uuid.UUID(simulation_id_str))
        return {
            "simulation_id": simulation_id_str,
            "status": job.status if job else "missing",
            "verdict": job.verdict if job else "inconclusive",
        }
