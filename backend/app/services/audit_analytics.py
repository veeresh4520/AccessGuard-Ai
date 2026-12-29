"""Phase 6 backend aggregation, exact-snapshot source viewer, triage, comparison, and report services."""

from __future__ import annotations

import hashlib
import html
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, ConflictError
from app.models.audit import (
    AgentRun,
    Audit,
    Finding,
    FindingReview,
    FindingTriageEvent,
    ReportArtifact,
    ScannerRun,
)
from app.models.ingestion import RepositorySnapshot
from app.models.project import Project
from app.models.source_file import SourceFile
from app.models.user import User

TRIAGE_STATES = {"open", "acknowledged", "dismissed", "accepted_risk", "resolved"}
REASON_REQUIRED_STATES = {"dismissed", "accepted_risk"}


def _norm_rel_path(path: str) -> str:
    p = (path or "").replace("\\", "/")
    while p.startswith("./"):
        p = p.removeprefix("./")
    return p.lstrip("/")


def _grouped_counts(db: Session, audit_id: uuid.UUID, column) -> dict[str, int]:
    rows = db.execute(
        select(column, func.count(Finding.id))
        .where(Finding.audit_id == audit_id)
        .group_by(column)
    ).all()
    return {str(k): int(v) for k, v in rows}


def get_audit_summary(db: Session, audit: Audit) -> dict[str, Any]:
    """Pure SQL aggregation for audit dashboard metrics (never loads all findings into Python)."""
    project = db.get(Project, audit.project_id)
    snapshot = db.get(RepositorySnapshot, audit.snapshot_id)

    total_reviewed = int(
        db.execute(select(func.count(Finding.id)).where(Finding.audit_id == audit.id)).scalar_one() or 0
    )
    by_severity = _grouped_counts(db, audit.id, Finding.severity)
    by_category = _grouped_counts(db, audit.id, Finding.category)
    by_agent = _grouped_counts(db, audit.id, Finding.agent_name)
    by_evidence = _grouped_counts(db, audit.id, Finding.evidence_status)
    by_triage = _grouped_counts(db, audit.id, Finding.triage_status)

    agent_rows = db.execute(
        select(AgentRun.status, func.count(AgentRun.id))
        .where(AgentRun.audit_id == audit.id)
        .group_by(AgentRun.status)
    ).all()
    agent_status_counts = {str(k): int(v) for k, v in agent_rows}

    scanners = list(db.execute(select(ScannerRun).where(ScannerRun.audit_id == audit.id)).scalars())

    return {
        "audit_id": str(audit.id),
        "project_id": str(audit.project_id),
        "project_name": project.name if project else "Unknown project",
        "snapshot_id": str(audit.snapshot_id),
        "snapshot_commit_sha": snapshot.commit_sha if snapshot else None,
        "snapshot_source_type": snapshot.source_type if snapshot else None,
        "status": audit.status,
        "stage": audit.stage,
        "llm_provider": audit.llm_provider,
        "llm_model": audit.llm_model,
        "duration_ms": audit.duration_ms,
        "created_at": audit.created_at.isoformat(),
        "started_at": audit.started_at.isoformat() if audit.started_at else None,
        "completed_at": audit.completed_at.isoformat() if audit.completed_at else None,
        "total_candidate_findings": audit.total_candidate_findings,
        "total_findings": total_reviewed,
        "rejected_findings": audit.rejected_findings,
        "by_severity": by_severity,
        "by_category": by_category,
        "by_agent": by_agent,
        "by_evidence_status": by_evidence,
        "by_triage_status": by_triage,
        "agent_status_counts": agent_status_counts,
        "token_usage": {
            "prompt_tokens": audit.total_prompt_tokens,
            "completion_tokens": audit.total_completion_tokens,
            "total_tokens": audit.total_tokens,
            "total_requests": audit.total_requests,
        },
        "coverage": audit.coverage_json,
        "scanners": [
            {
                "scanner": s.scanner,
                "version": s.version,
                "status": s.status,
                "files_scanned": s.files_scanned,
                "findings_count": s.findings_count,
                "error_message": s.error_message,
            }
            for s in scanners
        ],
        "disclaimer": (
            "Absence of findings does not guarantee the repository is bug-free or secure. "
            "No arbitrary security score is computed."
        ),
    }


def search_audit_findings(
    db: Session,
    audit_id: uuid.UUID,
    *,
    q: str | None = None,
    severity: str | None = None,
    category: str | None = None,
    agent_name: str | None = None,
    evidence_status: str | None = None,
    triage_status: str | None = None,
    file_path: str | None = None,
    sort_by: str = "severity",
    sort_dir: str = "asc",
    limit: int = 25,
    offset: int = 0,
) -> tuple[list[Finding], int]:
    """Server-side filtered, sorted (with unique id tie-breaker), offset-paginated findings search."""
    stmt = select(Finding).where(Finding.audit_id == audit_id)
    count_stmt = select(func.count(Finding.id)).where(Finding.audit_id == audit_id)

    def _apply(cond):
        nonlocal stmt, count_stmt
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    if q and q.strip():
        safe = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pat = f"%{safe}%"
        _apply(
            or_(
                Finding.title.ilike(pat, escape="\\"),
                Finding.description.ilike(pat, escape="\\"),
                Finding.relative_path.ilike(pat, escape="\\"),
                Finding.root_cause.ilike(pat, escape="\\"),
                Finding.fingerprint.ilike(pat, escape="\\"),
            )
        )
    if severity:
        _apply(Finding.severity == severity.lower().strip())
    if category:
        _apply(Finding.category == category.lower().strip())
    if agent_name:
        _apply(Finding.agent_name == agent_name.strip())
    if evidence_status:
        _apply(Finding.evidence_status == evidence_status.lower().strip())
    if triage_status:
        _apply(Finding.triage_status == triage_status.lower().strip())
    if file_path and file_path.strip():
        safe_fp = file_path.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        _apply(Finding.relative_path.ilike(f"%{safe_fp}%", escape="\\"))

    total = int(db.execute(count_stmt).scalar_one() or 0)

    is_desc = sort_dir.lower() == "desc"
    if sort_by == "location":
        order_col = Finding.relative_path.desc() if is_desc else Finding.relative_path.asc()
        stmt = stmt.order_by(order_col, Finding.start_line.asc(), Finding.id.asc())
    elif sort_by == "created_at":
        order_col = Finding.created_at.desc() if is_desc else Finding.created_at.asc()
        stmt = stmt.order_by(order_col, Finding.id.asc())
    else:
        # Stable severity ranking via SQL CASE + unique id tie-breaker
        from sqlalchemy import case

        sev_rank = case(
            (Finding.severity == "critical", 1),
            (Finding.severity == "high", 2),
            (Finding.severity == "medium", 3),
            (Finding.severity == "low", 4),
            (Finding.severity == "informational", 5),
            else_=6,
        )
        stmt = stmt.order_by(sev_rank.desc() if is_desc else sev_rank.asc(), Finding.created_at.desc(), Finding.id.asc())

    rows = list(db.execute(stmt.offset(offset).limit(limit)).scalars())
    return rows, total


def get_finding_source_slice(
    db: Session,
    finding: Finding,
    storage_root: str,
    *,
    context_lines: int = 25,
) -> dict[str, Any]:
    """Load exact read-only source from the finding's immutable snapshot (never from a newer snapshot)."""
    norm_rel = _norm_rel_path(finding.relative_path)
    snapshot = db.get(RepositorySnapshot, finding.snapshot_id)
    src_file = db.execute(
        select(SourceFile).where(
            SourceFile.snapshot_id == finding.snapshot_id,
            SourceFile.relative_path == norm_rel,
        )
    ).scalar_one_or_none()

    # Fail-closed: refuse reading raw snapshot bytes if indexed SourceFile metadata is missing
    if src_file is None:
        return {
            "status": "not_found",
            "snapshot_id": str(finding.snapshot_id),
            "relative_path": finding.relative_path,
            "language": "plaintext",
            "start_line": finding.start_line,
            "end_line": finding.end_line,
            "highlight_start": finding.start_line,
            "highlight_end": finding.end_line,
            "slice_start_line": finding.start_line,
            "content": None,
            "message": "Source metadata not indexed for this snapshot; direct disk read blocked.",
        }

    if src_file.is_sensitive:
        return {
            "status": "restricted_sensitive",
            "snapshot_id": str(finding.snapshot_id),
            "relative_path": finding.relative_path,
            "language": src_file.language,
            "start_line": finding.start_line,
            "end_line": finding.end_line,
            "highlight_start": finding.start_line,
            "highlight_end": finding.end_line,
            "slice_start_line": finding.start_line,
            "content": None,
            "message": "Source preview is restricted for sensitive files.",
        }

    if src_file.is_binary:
        return {
            "status": "unsupported_binary",
            "snapshot_id": str(finding.snapshot_id),
            "relative_path": finding.relative_path,
            "language": "plaintext",
            "start_line": finding.start_line,
            "end_line": finding.end_line,
            "highlight_start": finding.start_line,
            "highlight_end": finding.end_line,
            "slice_start_line": finding.start_line,
            "content": None,
            "message": "Binary files cannot be displayed in source preview.",
        }

    if not snapshot or not snapshot.storage_ref:
        return {
            "status": "unavailable",
            "snapshot_id": str(finding.snapshot_id),
            "relative_path": finding.relative_path,
            "language": src_file.language if src_file else "plaintext",
            "start_line": finding.start_line,
            "end_line": finding.end_line,
            "highlight_start": finding.start_line,
            "highlight_end": finding.end_line,
            "slice_start_line": finding.start_line,
            "content": finding.original_excerpt,
            "message": "Snapshot storage unavailable; showing stored redacted excerpt.",
        }

    root = Path(storage_root).resolve()
    snap_root = (root / snapshot.storage_ref).resolve()
    try:
        snap_root.relative_to(root)
        target = (snap_root / norm_rel).resolve()
        target.relative_to(snap_root)
    except ValueError:
        return {
            "status": "blocked",
            "snapshot_id": str(finding.snapshot_id),
            "relative_path": finding.relative_path,
            "language": "plaintext",
            "start_line": finding.start_line,
            "end_line": finding.end_line,
            "highlight_start": finding.start_line,
            "highlight_end": finding.end_line,
            "slice_start_line": finding.start_line,
            "content": None,
            "message": "Invalid source path.",
        }

    if not target.is_file():
        return {
            "status": "not_found",
            "snapshot_id": str(finding.snapshot_id),
            "relative_path": finding.relative_path,
            "language": src_file.language if src_file else "plaintext",
            "start_line": finding.start_line,
            "end_line": finding.end_line,
            "highlight_start": finding.start_line,
            "highlight_end": finding.end_line,
            "slice_start_line": finding.start_line,
            "content": finding.original_excerpt,
            "message": "File not found in snapshot storage; showing stored excerpt.",
        }

    try:
        size_bytes = target.stat().st_size
        if size_bytes > 1_048_576:
            return {
                "status": "too_large",
                "snapshot_id": str(finding.snapshot_id),
                "relative_path": finding.relative_path,
                "language": src_file.language,
                "start_line": finding.start_line,
                "end_line": finding.end_line,
                "highlight_start": finding.start_line,
                "highlight_end": finding.end_line,
                "slice_start_line": finding.start_line,
                "content": finding.original_excerpt,
                "message": "File exceeds 1 MB preview limit; showing stored excerpt.",
            }
        lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return {
            "status": "unavailable",
            "snapshot_id": str(finding.snapshot_id),
            "relative_path": finding.relative_path,
            "language": src_file.language,
            "start_line": finding.start_line,
            "end_line": finding.end_line,
            "highlight_start": finding.start_line,
            "highlight_end": finding.end_line,
            "slice_start_line": finding.start_line,
            "content": None,
            "message": "Unable to read source file from snapshot storage.",
        }
    slice_start = max(1, finding.start_line - context_lines)
    slice_end = min(len(lines), max(finding.end_line + context_lines, slice_start))
    snippet = "\n".join(lines[slice_start - 1 : slice_end])
    return {
        "status": "ok",
        "snapshot_id": str(finding.snapshot_id),
        "relative_path": finding.relative_path,
        "language": src_file.language if src_file else "plaintext",
        "start_line": finding.start_line,
        "end_line": finding.end_line,
        "slice_start_line": slice_start,
        "highlight_start": finding.start_line - slice_start + 1,
        "highlight_end": min(finding.end_line, slice_end) - slice_start + 1,
        "content": snippet,
        "message": None,
    }


def update_finding_triage(
    db: Session,
    finding: Finding,
    user: User,
    *,
    new_status: str,
    reason: str = "",
    notes: str = "",
    expected_version: int | None = None,
) -> Finding:
    """Transactional triage update with optimistic concurrency control."""
    norm = new_status.lower().strip()
    if norm not in TRIAGE_STATES:
        raise AppException(f"Invalid triage status '{new_status}'.", status_code=422, code="validation_error")
    if norm in REASON_REQUIRED_STATES and not reason.strip():
        raise AppException(
            f"A reason is required when marking a finding as '{norm}'.",
            status_code=422,
            code="validation_error",
        )

    prev_status = finding.triage_status
    stmt = update(Finding).where(Finding.id == finding.id)
    if expected_version is not None:
        stmt = stmt.where(Finding.triage_version == expected_version)
    res = db.execute(
        stmt.values(triage_status=norm, triage_version=Finding.triage_version + 1)
    )
    if res.rowcount == 0:
        db.rollback()
        raise ConflictError("Finding triage state was modified concurrently. Please refresh and retry.")

    db.add(
        FindingTriageEvent(
            finding_id=finding.id,
            audit_id=finding.audit_id,
            user_id=user.id,
            previous_status=prev_status,
            new_status=norm,
            reason=reason.strip()[:1000],
            notes=notes.strip()[:2000],
        )
    )
    db.commit()
    db.refresh(finding)
    return finding


def compare_audits(db: Session, base_audit: Audit, target_audit: Audit) -> dict[str, Any]:
    """Compare two audits using stable finding fingerprints, explicitly noting uncertainty."""
    base_findings = list(db.execute(select(Finding).where(Finding.audit_id == base_audit.id)).scalars())
    target_findings = list(db.execute(select(Finding).where(Finding.audit_id == target_audit.id)).scalars())

    base_map = {f.fingerprint: f for f in base_findings}
    target_map = {f.fingerprint: f for f in target_findings}

    def _brief(f: Finding) -> dict[str, Any]:
        return {
            "id": str(f.id),
            "fingerprint": f.fingerprint,
            "title": f.title,
            "severity": f.severity,
            "category": f.category,
            "relative_path": f.relative_path,
            "start_line": f.start_line,
            "triage_status": f.triage_status,
        }

    newly_detected = [_brief(target_map[fp]) for fp in target_map if fp not in base_map]
    recurring = [_brief(target_map[fp]) for fp in target_map if fp in base_map]
    not_detected = [_brief(base_map[fp]) for fp in base_map if fp not in target_map]

    uncertainties: list[str] = []
    if base_audit.project_id != target_audit.project_id:
        uncertainties.append("Audits belong to different projects; comparison results may not be meaningful.")
    if base_audit.snapshot_id != target_audit.snapshot_id:
        uncertainties.append("Audits analyzed different repository snapshots; line shifts or refactors may alter fingerprints.")
    if base_audit.llm_model != target_audit.llm_model:
        uncertainties.append(f"LLM model changed ({base_audit.llm_model} -> {target_audit.llm_model}).")
    if base_audit.status == "partial" or target_audit.status == "partial":
        uncertainties.append("At least one audit completed partially; missing findings are NOT confirmed fixed.")

    return {
        "base_audit_id": str(base_audit.id),
        "target_audit_id": str(target_audit.id),
        "base_snapshot_id": str(base_audit.snapshot_id),
        "target_snapshot_id": str(target_audit.snapshot_id),
        "counts": {
            "newly_detected": len(newly_detected),
            "recurring": len(recurring),
            "not_detected": len(not_detected),
        },
        "newly_detected": newly_detected,
        "recurring": recurring,
        "not_detected": not_detected,
        "uncertainties": uncertainties
        or ["Missing findings in the target audit are classified as 'not detected', not confirmed fixed."],
    }


def _record_report_artifact(db: Session, audit: Audit, user: User, fmt: str, payload_bytes: bytes) -> None:
    db.add(
        ReportArtifact(
            audit_id=audit.id,
            user_id=user.id,
            format=fmt,
            size_bytes=len(payload_bytes),
            sha256_hash=hashlib.sha256(payload_bytes).hexdigest(),
        )
    )
    db.commit()


def generate_json_report(db: Session, audit: Audit, user: User) -> bytes:
    summary = get_audit_summary(db, audit)
    findings = list(
        db.execute(select(Finding).where(Finding.audit_id == audit.id).order_by(Finding.created_at.asc())).scalars()
    )
    reviews = {
        str(r.finding_id): {"decision": r.decision, "rationale": r.rationale}
        for r in db.execute(select(FindingReview).where(FindingReview.audit_id == audit.id)).scalars()
        if r.finding_id
    }
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "findings": [
            {
                "id": str(f.id),
                "fingerprint": f.fingerprint,
                "title": f.title,
                "category": f.category,
                "severity": f.severity,
                "evidence_status": f.evidence_status,
                "confidence": f.confidence,
                "triage_status": f.triage_status,
                "runtime_verification_status": f.runtime_verification_status,
                "relative_path": f.relative_path,
                "start_line": f.start_line,
                "end_line": f.end_line,
                "excerpt": f.original_excerpt,
                "root_cause": f.root_cause,
                "suggested_fix": f.suggested_fix,
                "agent_name": f.agent_name,
                "prompt_version": f.prompt_version,
                "critic_review": reviews.get(str(f.id)),
                "limitations": f.limitations,
            }
            for f in findings
        ],
    }
    raw = json.dumps(report, indent=2).encode("utf-8")
    _record_report_artifact(db, audit, user, "json", raw)
    return raw


def generate_html_report(db: Session, audit: Audit, user: User) -> bytes:
    """Generate a self-contained, strictly HTML-escaped report (zero XSS from repo source)."""
    summary = get_audit_summary(db, audit)
    findings = list(
        db.execute(select(Finding).where(Finding.audit_id == audit.id).order_by(Finding.created_at.asc())).scalars()
    )
    esc = html.escape
    cards = []
    for f in findings:
        cards.append(
            f"<section class='card'>"
            f"<div class='meta'><span class='badge sev-{esc(f.severity)}'>{esc(f.severity.upper())}</span> "
            f"<span class='badge'>{esc(f.evidence_status)}</span> "
            f"<span class='badge'>triage: {esc(f.triage_status)}</span></div>"
            f"<h3>{esc(f.title)}</h3>"
            f"<p class='loc'>{esc(f.relative_path)}:{f.start_line}-{f.end_line} &middot; {esc(f.agent_name)}</p>"
            f"<pre>{esc(f.original_excerpt)}</pre>"
            f"<p><strong>Root cause:</strong> {esc(f.root_cause or 'Not provided')}</p>"
            f"<p><strong>Suggested fix:</strong> {esc(f.suggested_fix or 'Not provided')}</p>"
            f"</section>"
        )
    body_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>AccessGuard AI Report — {esc(summary['project_name'])}</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #FCFCF6; color: #001E2B; max-width: 960px; margin: 24px auto; padding: 0 16px; }}
  h1 {{ color: #00684A; }}
  .card {{ background: #FFFFFF; border: 1px solid #D5DAD3; border-radius: 8px; padding: 16px; margin-bottom: 14px; }}
  .loc {{ font-family: monospace; font-size: 12px; color: #5C6C75; }}
  pre {{ background: #F0F2E9; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 12px; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; border: 1px solid #D5DAD3; background: #F0F2E9; }}
  .sev-critical {{ color: #B42318; border-color: #B42318; }}
  .sev-high {{ color: #C2410C; border-color: #C2410C; }}
  .sev-medium {{ color: #A16207; border-color: #A16207; }}
</style>
</head>
<body>
  <h1>AccessGuard AI — Audit Report</h1>
  <p><strong>Project:</strong> {esc(summary['project_name'])} | <strong>Audit:</strong> {esc(summary['audit_id'])} | <strong>Status:</strong> {esc(summary['status'])}</p>
  <p><strong>Snapshot:</strong> {esc(summary['snapshot_id'])} | <strong>Total Findings:</strong> {summary['total_findings']} | <strong>Generated:</strong> {esc(datetime.now(timezone.utc).isoformat())}</p>
  <p style="color:#5C6C75;font-size:12px;">{esc(summary['disclaimer'])}</p>
  {''.join(cards) if cards else '<p>No findings recorded for this audit.</p>'}
</body>
</html>"""
    raw = body_html.encode("utf-8")
    _record_report_artifact(db, audit, user, "html", raw)
    return raw
