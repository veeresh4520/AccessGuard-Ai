"""Celery worker execution for Phase 10 UI/UX & Accessibility Auditing."""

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
from app.frontend_audit.orchestration.graph import build_frontend_audit_graph
from app.models.frontend_audit import (
    FrontendArtifact,
    FrontendAudit,
    FrontendAuditFinding,
    FrontendPerformanceMeasurement,
    FrontendRouteRecord,
)
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_cancelled(db: Session, audit_id: uuid.UUID) -> bool:
    st = db.execute(select(FrontendAudit.status).where(FrontendAudit.id == audit_id)).scalar_one_or_none()
    return st in {"cancellation_requested", "cancelled"}


def execute_frontend_audit_job(db: Session, audit_id: uuid.UUID) -> FrontendAudit | None:
    claimed = db.execute(
        update(FrontendAudit)
        .where(FrontendAudit.id == audit_id, FrontendAudit.status == "queued")
        .values(status="running", stage="validating_policy", started_at=_utc_now())
    )
    db.commit()
    if claimed.rowcount == 0:
        return db.get(FrontendAudit, audit_id)

    audit = db.get(FrontendAudit, audit_id)
    if audit is None:
        return None

    if audit.retry_count > 0:
        for model in (FrontendRouteRecord, FrontendAuditFinding, FrontendPerformanceMeasurement, FrontendArtifact):
            db.execute(delete(model).where(model.frontend_audit_id == audit.id))
        db.commit()

    t0 = time.perf_counter()

    def _on_stage(stage: str) -> None:
        db.execute(
            update(FrontendAudit)
            .where(
                FrontendAudit.id == audit.id,
                FrontendAudit.status.notin_(("cancellation_requested", "cancelled")),
            )
            .values(stage=stage)
        )
        db.commit()

    try:
        graph = build_frontend_audit_graph(
            is_cancelled=lambda: _is_cancelled(db, audit.id),
            on_stage=_on_stage,
        )
        final_state = graph.invoke({"request": audit.config_json})

        was_cancelled = _is_cancelled(db, audit.id) or bool(final_state.get("cancelled"))
        findings = [] if was_cancelled else (final_state.get("findings") or [])
        routes = [] if was_cancelled else (final_state.get("routes") or [])

        for r in routes:
            db.add(
                FrontendRouteRecord(
                    frontend_audit_id=audit.id,
                    route_path=r["route_path"],
                    source_file=r["source_file"],
                    route_type=r["route_type"],
                    status=r["status"],
                    skip_reason=r.get("skip_reason"),
                    http_status=r.get("http_status"),
                )
            )

        for f in findings:
            db.add(
                FrontendAuditFinding(
                    frontend_audit_id=audit.id,
                    fingerprint=f["fingerprint"],
                    category=f["category"],
                    rule_id=f["rule_id"],
                    severity=f["severity"],
                    confidence=f["confidence"],
                    title=f["title"],
                    route=f["route"],
                    viewport=f["viewport"],
                    element_locator=f["element_locator"],
                    dom_evidence=f["dom_evidence"],
                    expected_behavior=f["expected_behavior"],
                    observed_behavior=f["observed_behavior"],
                    reproduction_steps_json=f["reproduction_steps"],
                    source_path=f.get("source_path"),
                    source_line=f.get("source_line"),
                    source_mapping_confidence=f["source_mapping_confidence"],
                    user_impact=f["user_impact"],
                    suggested_correction=f["suggested_correction"],
                    wcag_references_json=f["wcag_references"],
                    evidence_status=f["evidence_status"],
                    manual_review_required=bool(f["manual_review_required"]),
                    affected_routes_json=f["affected_routes"],
                    affected_viewports_json=f["affected_viewports"],
                )
            )

        for p in final_state.get("performance") or []:
            db.add(
                FrontendPerformanceMeasurement(
                    frontend_audit_id=audit.id,
                    route=p["route"],
                    viewport=p["viewport"],
                    browser_version=p["browser_version"],
                    measurement_method=p["measurement_method"],
                    metrics_json=p,
                )
            )

        summary_bytes = json.dumps(
            {
                "audit_id": str(audit.id),
                "total_findings": len(findings),
                "total_routes": len(routes),
                "cancelled": was_cancelled,
            },
            sort_keys=True,
        ).encode("utf-8")
        db.add(
            FrontendArtifact(
                frontend_audit_id=audit.id,
                artifact_type="frontend_audit_summary",
                sha256_hash=hashlib.sha256(summary_bytes).hexdigest(),
                size_bytes=len(summary_bytes),
                metadata_json={"cleaned_up": bool(final_state.get("cleaned_up", True))},
            )
        )

        audit.total_routes = len(routes)
        audit.total_findings = len(findings)
        audit.rejected_findings = len(final_state.get("rejected") or [])
        audit.visual_ai_status = final_state.get("visual_ai_status", "unavailable")
        audit.duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        audit.completed_at = _utc_now()
        if was_cancelled:
            audit.status = "cancelled"
            audit.stage = "cancelled"
        elif not final_state.get("allowed", True):
            audit.status = "blocked"
            audit.stage = final_state.get("status_override") or "blocked"
            audit.error_message = final_state.get("policy_reason")
        else:
            audit.status = "completed"
            audit.stage = "completed"
        db.commit()
        return audit
    except Exception as exc:
        logger.exception("Frontend audit failed: id=%s", audit_id)
        db.rollback()
        a = db.get(FrontendAudit, audit_id)
        if a:
            a.status = "failed"
            a.stage = "failed"
            a.error_code = "frontend_audit_error"
            a.error_message = f"Frontend audit failed: {type(exc).__name__}"
            a.completed_at = _utc_now()
            db.commit()
        return a


@celery_app.task(
    name="app.workers.frontend_audit_tasks.run_frontend_audit_job",
    soft_time_limit=180,
    time_limit=210,
)
def run_frontend_audit_job_task(audit_id_str: str) -> dict:
    session_factory = get_session_factory()
    with session_factory() as db:
        audit = execute_frontend_audit_job(db, uuid.UUID(audit_id_str))
        return {
            "audit_id": audit_id_str,
            "status": audit.status if audit else "missing",
            "total_findings": audit.total_findings if audit else 0,
        }
