"""Celery background execution for Phase 5 multi-agent LangGraph audits."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from celery.exceptions import SoftTimeLimitExceeded
from redis import Redis
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.agents.graph import build_audit_graph
from app.core.config import get_settings
from app.database.session import get_session_factory
from app.llm.circuit_breaker import CircuitBreaker
from app.llm.exceptions import LLMProviderNotConfiguredError
from app.llm.provider_factory import create_llm_provider
from app.llm.rate_limiter import RedisRateLimiter
from app.llm.retry_policy import RetryPolicy
from app.llm.usage_tracker import UsageTracker
from app.models.audit import (
    AgentRun,
    AgentToolCall,
    Audit,
    AuditCheckpoint,
    AuditTask,
    CandidateFinding,
    Finding,
    FindingEvidence,
    FindingReview,
    LLMUsageRecord,
    ScannerRun,
)
from app.models.ingestion import RepositorySnapshot
from app.models.source_file import SourceFile
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_cancelled(db: Session, audit_id: uuid.UUID) -> bool:
    st = db.execute(select(Audit.status).where(Audit.id == audit_id)).scalar_one_or_none()
    return st in {"cancellation_requested", "cancelled"}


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


def execute_audit_job(db: Session, audit_id: uuid.UUID, *, provider_override=None) -> Audit | None:
    """Execute one audit atomically using LangGraph + deterministic scanners + optional LLM."""
    settings = get_settings()
    # Atomic claim to prevent duplicate execution under redelivery
    claimed = db.execute(
        update(Audit)
        .where(Audit.id == audit_id, Audit.status == "queued")
        .values(status="planning", stage="initializing", started_at=_utc_now())
    )
    db.commit()
    if claimed.rowcount == 0:
        return db.get(Audit, audit_id)

    audit = db.get(Audit, audit_id)
    if audit is None:
        return None

    # Clean up prior child artifacts if this audit_id is being retried
    if audit.retry_count > 0:
        finding_ids = select(Finding.id).where(Finding.audit_id == audit.id)
        db.execute(delete(FindingEvidence).where(FindingEvidence.finding_id.in_(finding_ids)))
        for model in (
            FindingReview,
            Finding,
            CandidateFinding,
            ScannerRun,
            AgentToolCall,
            AgentRun,
            AuditTask,
            LLMUsageRecord,
            AuditCheckpoint,
        ):
            db.execute(delete(model).where(model.audit_id == audit.id))
        audit.total_candidate_findings = 0
        audit.total_findings = 0
        audit.rejected_findings = 0
        audit.total_prompt_tokens = 0
        audit.total_completion_tokens = 0
        audit.total_tokens = 0
        audit.total_requests = 0
        db.commit()

    t0 = time.perf_counter()
    snapshot = db.get(RepositorySnapshot, audit.snapshot_id)
    if snapshot is None:
        audit.status = "failed"
        audit.error_code = "snapshot_not_found"
        audit.error_message = "Associated repository snapshot does not exist."
        audit.completed_at = _utc_now()
        db.commit()
        return audit

    cfg = audit.config_json or {}
    use_llm = bool(cfg.get("use_llm", True))
    run_scanners = bool(cfg.get("run_scanners", settings.scanner_enabled))
    max_tasks = int(cfg.get("max_tasks", settings.audit_max_tasks))
    token_budget = int(cfg.get("token_budget") or settings.audit_max_token_budget)

    provider = provider_override
    provider_warning: str | None = None
    if provider is None and use_llm:
        try:
            provider = create_llm_provider(settings)
        except LLMProviderNotConfiguredError as exc:
            provider = None
            provider_warning = str(exc)

    audit.llm_provider = provider.provider_name if provider else "disabled"
    audit.llm_model = provider.model_name if provider else None
    audit.stage = "scanning"
    db.commit()

    redis_client = None
    try:
        redis_client = Redis.from_url(settings.redis_url, socket_timeout=settings.redis_socket_timeout)
    except Exception:
        redis_client = None

    rate_limiter = RedisRateLimiter(
        redis_client=redis_client,
        rpm_limit=settings.llm_rpm_limit,
        tpm_limit=settings.llm_tpm_limit,
        daily_request_budget=settings.llm_daily_request_budget,
    )
    retry_policy = RetryPolicy(max_retries=settings.llm_max_retries)
    circuit_breaker = CircuitBreaker(
        failure_threshold=settings.llm_circuit_failure_threshold,
        reset_seconds=settings.llm_circuit_reset_seconds,
    )
    usage_tracker = UsageTracker(
        token_budget=token_budget,
        request_budget=settings.llm_daily_request_budget,
    )

    def _save_checkpoint(node_name: str, step_idx: int, state_summary: dict) -> None:
        db.add(AuditCheckpoint(audit_id=audit.id, node_name=node_name, step_index=step_idx, state_json=state_summary))
        next_status = None
        if node_name == "run_scanners":
            next_status = "planning"
        elif node_name == "supervisor_plan":
            next_status = "analyzing"
        elif node_name == "validate_and_deduplicate":
            next_status = "reviewing"
        if next_status is not None:
            # Conditional SQL UPDATE preserves concurrent cancellation_requested / cancelled
            db.execute(
                update(Audit)
                .where(
                    Audit.id == audit.id,
                    Audit.status.notin_(("cancellation_requested", "cancelled")),
                )
                .values(status=next_status, stage=next_status)
            )
        db.commit()

    snapshot_root = _resolve_snapshot_root(settings.storage_root, snapshot.storage_ref)

    try:
        graph, toolkit = build_audit_graph(
            db=db,
            snapshot_id=snapshot.id,
            snapshot_root=snapshot_root,
            provider=provider,
            rate_limiter=rate_limiter,
            retry_policy=retry_policy,
            circuit_breaker=circuit_breaker,
            usage_tracker=usage_tracker,
            max_tasks=max_tasks,
            max_output_tokens=settings.llm_max_output_tokens,
            scanner_enabled=run_scanners,
            scanner_timeout_seconds=settings.scanner_timeout_seconds,
            is_cancelled=lambda: _is_cancelled(db, audit.id),
            on_checkpoint=_save_checkpoint,
        )

        final_state = graph.invoke(
            {
                "audit_id": str(audit.id),
                "project_id": str(audit.project_id),
                "snapshot_id": str(snapshot.id),
                "user_id": str(audit.user_id),
                "candidate_findings": [],
                "agent_runs": [],
                "reviewed_files": [],
                "errors": [],
                "cancelled": False,
            }
        )

        if final_state.get("cancelled") or _is_cancelled(db, audit.id):
            audit.status = "cancelled"
            audit.stage = "cancelled"
            audit.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            audit.completed_at = _utc_now()
            db.commit()
            return audit

        # Persist scanner runs
        for sr in final_state.get("scanner_results") or []:
            db.add(
                ScannerRun(
                    audit_id=audit.id,
                    scanner=sr["scanner"],
                    version=sr["version"],
                    status=sr["status"],
                    files_scanned=sr.get("files_scanned", 0),
                    findings_count=len(sr.get("findings") or []),
                    duration_ms=sr.get("duration_ms", 0.0),
                    error_message=sr.get("error"),
                )
            )

        # Persist planned tasks
        task_id_map: dict[str, uuid.UUID] = {}
        for t in final_state.get("planned_tasks") or []:
            row = AuditTask(
                audit_id=audit.id,
                agent_name=t["agent_name"],
                objective=t["objective"],
                target_files=t.get("target_files") or [],
                retrieval_queries=t.get("retrieval_queries") or [],
                priority=int(t.get("priority") or 2),
                status="completed",
                token_budget=int(t.get("token_budget") or 4000),
                completed_at=_utc_now(),
            )
            db.add(row)
            db.flush()
            task_id_map[str(t.get("task_id"))] = row.id

        # Persist agent runs
        for ar in final_state.get("agent_runs") or []:
            db.add(
                AgentRun(
                    audit_id=audit.id,
                    task_id=task_id_map.get(str(ar.get("task_id"))),
                    agent_name=ar["agent_name"],
                    prompt_name=ar["prompt_name"],
                    prompt_version=ar["prompt_version"],
                    prompt_checksum=ar["prompt_checksum"],
                    llm_provider=ar["llm_provider"],
                    llm_model=ar.get("llm_model"),
                    status=ar["status"],
                    findings_count=int(ar.get("findings_count") or 0),
                    prompt_tokens=int(ar.get("prompt_tokens") or 0),
                    completion_tokens=int(ar.get("completion_tokens") or 0),
                    token_measurement=ar.get("token_measurement") or "none",
                    duration_ms=ar.get("duration_ms"),
                    error_message=ar.get("error_message"),
                    completed_at=_utc_now(),
                )
            )

        # Persist tool calls
        for tc in toolkit.invocations:
            db.add(
                AgentToolCall(
                    audit_id=audit.id,
                    tool_name=tc["tool_name"],
                    input_summary=tc["input_summary"],
                    result_count=tc["result_count"],
                    truncated=tc["truncated"],
                    duration_ms=tc["duration_ms"],
                    status=tc["status"],
                )
            )

        # Build source file map for exact foreign keys
        src_map = {
            sf.relative_path.replace("\\", "/"): sf.id
            for sf in db.execute(select(SourceFile).where(SourceFile.snapshot_id == snapshot.id)).scalars()
        }

        # Persist candidate findings (valid + invalid/duplicate)
        deduped = final_state.get("deduplicated_findings") or []
        invalid_list = final_state.get("invalid_candidates") or []
        decisions_by_fp = {d["fingerprint"]: d for d in (final_state.get("critic_decisions") or [])}

        for inv in invalid_list:
            raw = inv["candidate"]
            db.add(
                CandidateFinding(
                    audit_id=audit.id,
                    snapshot_id=snapshot.id,
                    fingerprint=raw.get("fingerprint") or "",
                    source_type=raw.get("source_type") or "agent",
                    agent_name=raw.get("agent_name") or "unknown",
                    category=raw.get("category") or "unknown",
                    title=str(raw.get("title") or "")[:240],
                    severity=raw.get("severity") or "medium",
                    confidence=raw.get("confidence") or "medium",
                    relative_path=raw.get("relative_path") or "",
                    start_line=int(raw.get("start_line") or 1),
                    end_line=int(raw.get("end_line") or 1),
                    excerpt=str(raw.get("original_excerpt") or "")[:1000],
                    payload_json=raw,
                    validation_status="duplicate" if inv.get("duplicate") else "invalid",
                    validation_reason=str(inv.get("reason") or ""),
                )
            )

        accepted_count = 0
        rejected_count = 0
        for raw in deduped:
            fp = raw.get("fingerprint") or ""
            cf = CandidateFinding(
                audit_id=audit.id,
                snapshot_id=snapshot.id,
                fingerprint=fp,
                source_type=raw.get("source_type") or "agent",
                agent_name=raw.get("agent_name") or "unknown",
                category=raw.get("category") or "unknown",
                title=str(raw.get("title") or "")[:240],
                severity=raw.get("severity") or "medium",
                confidence=raw.get("confidence") or "medium",
                relative_path=raw.get("relative_path") or "",
                start_line=int(raw.get("start_line") or 1),
                end_line=int(raw.get("end_line") or 1),
                excerpt=str(raw.get("original_excerpt") or "")[:1000],
                payload_json=raw,
                validation_status="valid",
                validation_reason="Validated against snapshot source.",
            )
            db.add(cf)
            db.flush()

            decision_obj = decisions_by_fp.get(fp) or {"decision": "accept", "rationale": ""}
            decision = decision_obj.get("decision", "accept")
            if decision == "reject":
                rejected_count += 1
                db.add(
                    FindingReview(
                        audit_id=audit.id,
                        candidate_finding_id=cf.id,
                        reviewer_agent="critic",
                        decision="reject",
                        reviewed_severity=decision_obj.get("reviewed_severity"),
                        rationale=decision_obj.get("rationale") or "",
                        contradictory_evidence=decision_obj.get("contradictory_evidence") or "",
                    )
                )
                continue

            ev_status = (
                "evidence_supported"
                if (raw.get("source_type") == "scanner" or raw.get("scanner_evidence"))
                else ("insufficient_evidence" if decision == "insufficient_evidence" else "suspected")
            )
            rel_norm = str(raw.get("relative_path") or "").replace("\\", "/").lstrip("./")
            finding = Finding(
                audit_id=audit.id,
                project_id=audit.project_id,
                snapshot_id=snapshot.id,
                source_file_id=src_map.get(rel_norm),
                fingerprint=fp,
                category=raw.get("category") or "logical_error",
                title=str(raw.get("title") or "")[:240],
                description=str(raw.get("root_cause") or ""),
                severity=decision_obj.get("reviewed_severity") or raw.get("severity") or "medium",
                evidence_status=ev_status,
                confidence=raw.get("confidence") or "medium",
                runtime_verification_status="pending",
                relative_path=rel_norm,
                start_line=int(raw.get("start_line") or 1),
                end_line=int(raw.get("end_line") or 1),
                original_excerpt=str(raw.get("original_excerpt") or "")[:1500],
                root_cause=str(raw.get("root_cause") or ""),
                failure_explanation=str(raw.get("failure_explanation") or ""),
                trigger_conditions=str(raw.get("trigger_conditions") or ""),
                failure_scenario=str(raw.get("failure_scenario") or ""),
                impact=str(raw.get("impact") or ""),
                suggested_fix=str(raw.get("suggested_fix") or ""),
                suggested_code=str(raw.get("suggested_code") or ""),
                suggested_tests=raw.get("suggested_tests") or [],
                scanner_evidence=raw.get("scanner_evidence") or [],
                agent_name=raw.get("agent_name") or "unknown",
                prompt_version=raw.get("prompt_version") or "v1",
                llm_model=raw.get("llm_model"),
                limitations=raw.get("limitations") or "Static analysis only; runtime verification pending.",
            )
            db.add(finding)
            db.flush()
            accepted_count += 1

            db.add(
                FindingEvidence(
                    finding_id=finding.id,
                    evidence_type="scanner_match" if raw.get("source_type") == "scanner" else "source_excerpt",
                    relative_path=rel_norm,
                    start_line=finding.start_line,
                    end_line=finding.end_line,
                    excerpt=finding.original_excerpt,
                    metadata_json={"scanner_evidence": raw.get("scanner_evidence") or []},
                )
            )
            db.add(
                FindingReview(
                    audit_id=audit.id,
                    finding_id=finding.id,
                    candidate_finding_id=cf.id,
                    reviewer_agent="critic",
                    decision=decision,
                    reviewed_severity=decision_obj.get("reviewed_severity"),
                    rationale=decision_obj.get("rationale") or "",
                    contradictory_evidence=decision_obj.get("contradictory_evidence") or "",
                )
            )

        # Persist LLM usage records
        for rec in usage_tracker.records:
            db.add(
                LLMUsageRecord(
                    audit_id=audit.id,
                    user_id=audit.user_id,
                    agent_name=rec["agent_name"],
                    provider=rec["provider"],
                    model=rec["model"],
                    prompt_tokens=rec["prompt_tokens"],
                    completion_tokens=rec["completion_tokens"],
                    total_tokens=rec["total_tokens"],
                    measurement=rec["measurement"],
                    latency_ms=rec["latency_ms"],
                    status=rec["status"],
                    error_code=rec.get("error_code"),
                )
            )

        usage_summary = usage_tracker.summary()
        errors = list(final_state.get("errors") or [])
        if provider_warning:
            errors.append(provider_warning)

        audit.total_candidate_findings = len(deduped) + len(invalid_list)
        audit.total_findings = accepted_count
        audit.rejected_findings = rejected_count
        audit.total_prompt_tokens = usage_summary["prompt_tokens"]
        audit.total_completion_tokens = usage_summary["completion_tokens"]
        audit.total_tokens = usage_summary["total_tokens"]
        audit.total_requests = usage_summary["requests"]
        audit.coverage_json = final_state.get("coverage") or {}
        audit.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        audit.completed_at = _utc_now()
        if errors:
            audit.status = "partial"
            audit.stage = "completed_with_warnings"
            audit.error_code = "partial_agent_failure"
            audit.error_message = "; ".join(errors)[:1000]
        else:
            audit.status = "completed"
            audit.stage = "completed"
        db.commit()
        return audit

    except SoftTimeLimitExceeded:
        db.rollback()
        a = db.get(Audit, audit_id)
        if a:
            a.status = "failed"
            a.stage = "timed_out"
            a.error_code = "audit_timeout"
            a.error_message = "Audit exceeded worker soft time limit."
            a.completed_at = _utc_now()
            db.commit()
        return a
    except Exception as exc:
        logger.exception("Audit job failed: audit_id=%s", audit_id)
        db.rollback()
        a = db.get(Audit, audit_id)
        if a:
            a.status = "failed"
            a.stage = "failed"
            a.error_code = "audit_execution_error"
            a.error_message = f"Audit failed unexpectedly: {type(exc).__name__}"
            a.completed_at = _utc_now()
            db.commit()
        return a


@celery_app.task(
    name="app.workers.audit_tasks.run_audit_job",
    soft_time_limit=300,
    time_limit=330,
)
def run_audit_job_task(audit_id_str: str) -> dict:
    session_factory = get_session_factory()
    with session_factory() as db:
        audit = execute_audit_job(db, uuid.UUID(audit_id_str))
        return {
            "audit_id": audit_id_str,
            "status": audit.status if audit else "missing",
            "total_findings": audit.total_findings if audit else 0,
        }
