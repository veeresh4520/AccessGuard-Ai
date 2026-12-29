"""REST & SSE API endpoints for Phase 9 Failure Simulation & Chaos Engineering."""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.database.session import get_db, get_session_factory
from app.llm.exceptions import LLMProviderNotConfiguredError
from app.llm.provider_factory import create_llm_provider
from app.models.ingestion import RepositorySnapshot
from app.models.project import Project
from app.models.simulation import (
    FaultInjectionEvent,
    InvariantResult,
    RecoveryResult,
    SimulationArtifact,
    SimulationJob,
    SimulationMetric,
    SimulationPlan,
)
from app.models.user import User
from app.simulation.agents.planner import generate_experiment_proposals
from app.simulation.fixtures.synthetic_apps import DEFAULT_FIXTURE_BY_SCENARIO
from app.simulation.policies.safety_policy import (
    SIMULATION_POLICY_VERSION,
    detect_simulation_capabilities,
    validate_experiment_policy,
)
from app.simulation.scenarios.registry import get_scenario
from app.simulation.schemas.simulation import (
    CapabilitiesResponse,
    CreateSimulationPlanRequest,
    StartSimulationRequest,
)
from app.simulation.services.dependency_discovery import discover_dependencies
from app.workers.simulation_tasks import run_simulation_job_task

router = APIRouter(tags=["simulations"])


def _verify_snapshot_owner(db: Session, snapshot_id: uuid.UUID, user: User) -> tuple[RepositorySnapshot, Project]:
    snap = db.get(RepositorySnapshot, snapshot_id)
    if snap is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Snapshot not found.")
    proj = db.get(Project, snap.project_id)
    if proj is None or proj.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this snapshot.")
    return snap, proj


def _verify_plan_owner(db: Session, plan_id: uuid.UUID, user: User) -> SimulationPlan:
    plan = db.get(SimulationPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation plan not found.")
    if plan.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this simulation plan.")
    return plan


def _verify_sim_owner(db: Session, simulation_id: uuid.UUID, user: User) -> SimulationJob:
    job = db.get(SimulationJob, simulation_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation job not found.")
    if job.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this simulation.")
    return job


def _serialize_plan(p: SimulationPlan) -> dict:
    return {
        "id": str(p.id),
        "project_id": str(p.project_id),
        "snapshot_id": str(p.snapshot_id),
        "status": p.status,
        "policy_version": p.policy_version,
        "planning_mode": p.planning_mode,
        "dependencies": p.dependencies_json,
        "proposals": p.proposals_json,
        "llm_provider": p.llm_provider,
        "llm_model": p.llm_model,
        "total_tokens": p.total_tokens,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def _serialize_job(j: SimulationJob) -> dict:
    return {
        "id": str(j.id),
        "plan_id": str(j.plan_id) if j.plan_id else None,
        "project_id": str(j.project_id),
        "snapshot_id": str(j.snapshot_id),
        "scenario_type": j.scenario_type,
        "execution_mode": j.execution_mode,
        "fixture_id": j.fixture_id,
        "target_identifier": j.target_identifier,
        "policy_version": j.policy_version,
        "status": j.status,
        "stage": j.stage,
        "verdict": j.verdict,
        "verdict_reason": j.verdict_reason,
        "analysis": j.analysis_json,
        "duration_ms": j.duration_ms,
        "retry_count": j.retry_count,
        "error_code": j.error_code,
        "error_message": j.error_message,
        "created_at": j.created_at.isoformat() if j.created_at else None,
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "completed_at": j.completed_at.isoformat() if j.completed_at else None,
    }


@router.get("/simulation/capabilities", response_model=CapabilitiesResponse)
def get_simulation_capabilities(
    _: User = Depends(get_current_user),
):
    return detect_simulation_capabilities()


@router.post("/snapshots/{snapshot_id}/simulation-plans", status_code=status.HTTP_201_CREATED)
def create_simulation_plan(
    snapshot_id: uuid.UUID,
    payload: CreateSimulationPlanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    snap, proj = _verify_snapshot_owner(db, snapshot_id, current_user)
    deps = discover_dependencies(db, snap.id)

    provider = None
    if payload.use_llm:
        try:
            provider = create_llm_provider(get_settings())
        except LLMProviderNotConfiguredError:
            provider = None

    proposals, mode, usage = generate_experiment_proposals(
        deps,
        focus_scenarios=payload.focus_scenarios,
        provider=provider,
    )
    plan = SimulationPlan(
        project_id=proj.id,
        user_id=current_user.id,
        snapshot_id=snap.id,
        status="ready",
        policy_version=SIMULATION_POLICY_VERSION,
        planning_mode=mode,
        dependencies_json=[d.model_dump() for d in deps],
        proposals_json=[pr.model_dump() for pr in proposals],
        llm_provider=usage.get("provider"),
        llm_model=usage.get("model"),
        total_tokens=int(usage.get("total_tokens") or 0),
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return _serialize_plan(plan)


@router.get("/simulation-plans/{plan_id}")
def get_simulation_plan(
    plan_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _serialize_plan(_verify_plan_owner(db, plan_id, current_user))


@router.post("/simulation-plans/{plan_id}/experiments", status_code=status.HTTP_202_ACCEPTED)
def start_simulation_experiment(
    plan_id: uuid.UUID,
    payload: StartSimulationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    plan = _verify_plan_owner(db, plan_id, current_user)

    # Idempotency check scoped to user + plan
    if payload.idempotency_key:
        existing = db.execute(
            select(SimulationJob).where(
                SimulationJob.plan_id == plan.id,
                SimulationJob.user_id == current_user.id,
                SimulationJob.idempotency_key == payload.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return _serialize_job(existing)

    scenario = get_scenario(payload.scenario_type)
    allowed, verdict_override, reason = validate_experiment_policy(payload, scenario)
    if not allowed:
        http_code = (
            status.HTTP_400_BAD_REQUEST
            if verdict_override in {"unsupported", "security_policy_blocked"}
            else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        raise HTTPException(
            status_code=http_code,
            detail={"verdict": verdict_override, "message": reason},
        )

    fixture_id = payload.fixture_id or DEFAULT_FIXTURE_BY_SCENARIO.get(payload.scenario_type, "")
    job = SimulationJob(
        plan_id=plan.id,
        project_id=plan.project_id,
        user_id=current_user.id,
        snapshot_id=plan.snapshot_id,
        scenario_type=payload.scenario_type,
        execution_mode=payload.execution_mode,
        fixture_id=fixture_id,
        target_identifier=payload.target_identifier,
        policy_version=SIMULATION_POLICY_VERSION,
        idempotency_key=payload.idempotency_key,
        config_json=payload.model_dump(mode="json"),
        status="queued",
        stage="queued",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        async_res = run_simulation_job_task.delay(str(job.id))
        job.celery_task_id = async_res.id
        db.commit()
        db.refresh(job)
    except Exception:
        job.error_code = "broker_unavailable"
        job.error_message = "Celery broker unavailable; simulation remains queued."
        db.commit()

    return _serialize_job(job)


@router.get("/simulations/{simulation_id}")
def get_simulation(
    simulation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _serialize_job(_verify_sim_owner(db, simulation_id, current_user))


@router.get("/simulations/{simulation_id}/metrics")
def get_simulation_metrics(
    simulation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = _verify_sim_owner(db, simulation_id, current_user)
    rows = list(db.execute(select(SimulationMetric).where(SimulationMetric.simulation_id == job.id)).scalars())
    return {
        "simulation_id": str(job.id),
        "metrics": [
            {
                "phase": r.phase,
                "request_count": r.request_count,
                "success_count": r.success_count,
                "failure_count": r.failure_count,
                "status_codes": r.status_codes_json,
                "error_rate": r.error_rate,
                "avg_latency_ms": r.avg_latency_ms,
                "median_latency_ms": r.median_latency_ms,
                "p95_latency_ms": r.p95_latency_ms,
                "p99_latency_ms": r.p99_latency_ms,
                "retry_count": r.retry_count,
                "duplicate_operations": r.duplicate_operations,
                "sample_size": r.sample_size,
                "tail_latency_reliable": r.tail_latency_reliable,
                "measurement_source": r.measurement_source,
            }
            for r in rows
        ],
    }


@router.get("/simulations/{simulation_id}/invariants")
def get_simulation_invariants(
    simulation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = _verify_sim_owner(db, simulation_id, current_user)
    rows = list(db.execute(select(InvariantResult).where(InvariantResult.simulation_id == job.id)).scalars())
    return {
        "simulation_id": str(job.id),
        "invariants": [
            {
                "invariant_id": r.invariant_id,
                "name": r.name,
                "status": r.status,
                "expected": r.expected_json.get("value"),
                "actual": r.actual_json.get("value"),
                "evidence": r.evidence,
                "message": r.message,
            }
            for r in rows
        ],
    }


@router.get("/simulations/{simulation_id}/recovery")
def get_simulation_recovery(
    simulation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = _verify_sim_owner(db, simulation_id, current_user)
    row = db.execute(select(RecoveryResult).where(RecoveryResult.simulation_id == job.id)).scalar_one_or_none()
    if row is None:
        return {"simulation_id": str(job.id), "recovery": None}
    return {
        "simulation_id": str(job.id),
        "recovery": {
            "fault_removed": row.fault_removed,
            "health_restored": row.health_restored,
            "invariants_restored": row.invariants_restored,
            "recovery_mode": row.recovery_mode,
            "recovery_duration_ms": row.recovery_duration_ms,
            "residual_issues": row.residual_issues_json,
        },
    }


@router.get("/simulations/{simulation_id}/artifacts")
def get_simulation_artifacts(
    simulation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = _verify_sim_owner(db, simulation_id, current_user)
    rows = list(db.execute(select(SimulationArtifact).where(SimulationArtifact.simulation_id == job.id)).scalars())
    events = list(db.execute(select(FaultInjectionEvent).where(FaultInjectionEvent.simulation_id == job.id)).scalars())
    return {
        "simulation_id": str(job.id),
        "artifacts": [
            {
                "id": str(r.id),
                "artifact_type": r.artifact_type,
                "sha256_hash": r.sha256_hash,
                "size_bytes": r.size_bytes,
                "metadata": r.metadata_json,
            }
            for r in rows
        ],
        "fault_events": [
            {
                "scenario_type": e.scenario_type,
                "target_identifier": e.target_identifier,
                "mechanism": e.mechanism,
                "parameters": e.parameters_json,
                "duration_ms": e.duration_ms,
                "cleaned_up": e.cleaned_up,
            }
            for e in events
        ],
    }


@router.get("/simulations/{simulation_id}/events")
async def stream_simulation_events(
    simulation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    max_ticks: int = Query(default=30, ge=1, le=120),
):
    _verify_sim_owner(db, simulation_id, current_user)
    session_factory = get_session_factory()

    async def _gen():
        for _ in range(max_ticks):
            with session_factory() as poll_db:
                j = poll_db.get(SimulationJob, simulation_id)
                if j is None:
                    break
                payload = {"status": j.status, "stage": j.stage, "verdict": j.verdict}
            yield f"data: {json.dumps(payload)}\n\n"
            if payload["status"] in {"completed", "failed", "cancelled", "blocked"}:
                break
            await asyncio.sleep(1.0)

    return StreamingResponse(_gen(), media_type="text/event-stream")


@router.post("/simulations/{simulation_id}/cancel")
def cancel_simulation(
    simulation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = _verify_sim_owner(db, simulation_id, current_user)
    if job.status in {"completed", "failed", "cancelled", "blocked"}:
        return _serialize_job(job)
    job.status = "cancelled" if job.status == "queued" else "cancellation_requested"
    job.stage = job.status
    db.commit()
    db.refresh(job)
    return _serialize_job(job)


@router.post("/simulations/{simulation_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_simulation(
    simulation_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = _verify_sim_owner(db, simulation_id, current_user)
    if job.status not in {"failed", "cancelled"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only failed or cancelled simulations can be retried (current status: {job.status}).",
        )
    if job.retry_count >= job.max_retries:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Maximum retry limit reached for this simulation.",
        )
    job.retry_count += 1
    job.status = "queued"
    job.stage = "queued"
    job.verdict = "inconclusive"
    job.verdict_reason = ""
    job.analysis_json = {}
    job.completed_at = None
    job.error_code = None
    job.error_message = None
    db.commit()
    db.refresh(job)
    try:
        async_res = run_simulation_job_task.delay(str(job.id))
        job.celery_task_id = async_res.id
        db.commit()
    except Exception:
        job.error_code = "broker_unavailable"
        job.error_message = "Celery broker unavailable; simulation remains queued."
        db.commit()
    return _serialize_job(job)
