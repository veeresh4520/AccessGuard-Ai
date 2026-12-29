"""Phase 6 tests: SQL aggregation, search/filter/pagination, source slice, triage OCC, compare, XSS-safe reports, 403 isolation, and 1,000-finding perf measurement."""

from __future__ import annotations

import time
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.audit import Audit, Finding
from app.models.ingestion import RepositorySnapshot
from app.models.project import Project
from app.models.source_file import SourceFile
from app.models.user import User
from app.services.audit_analytics import (
    compare_audits,
    generate_html_report,
    generate_json_report,
    get_audit_summary,
    get_finding_source_slice,
    search_audit_findings,
)


def _seed_audit(db: Session, tmp_path: Path, *, email: str = "p6a@example.com"):
    snap_dir = tmp_path / "snapshots" / f"s_{uuid.uuid4().hex[:6]}"
    (snap_dir / "src").mkdir(parents=True)
    code = "line1\nline2\nconst sql = 'SELECT * FROM t WHERE id=' + id;\nline4\nline5\n"
    (snap_dir / "src" / "repo.ts").write_text(code, encoding="utf-8")
    (snap_dir / ".env").write_text("API_KEY=secret123456\n", encoding="utf-8")

    user = User(email=email, username=email.split("@")[0] + uuid.uuid4().hex[:4], password_hash="x", is_active=True)
    db.add(user)
    db.flush()
    proj = Project(user_id=user.id, name=f"P6_{uuid.uuid4().hex[:6]}")
    db.add(proj)
    db.flush()
    snap = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=proj.id,
        source_type="zip",
        storage_ref=str(snap_dir.relative_to(tmp_path)).replace("\\", "/"),
        manifest_hash="0" * 64,
        status="completed",
    )
    db.add(snap)
    db.flush()
    db.add(
        SourceFile(
            project_id=proj.id,
            snapshot_id=snap.id,
            relative_path="src/repo.ts",
            file_name="repo.ts",
            extension=".ts",
            language="TypeScript",
            size_bytes=len(code),
            sha256_hash="a" * 64,
            is_binary=False,
            is_excluded=False,
            is_sensitive=False,
        )
    )
    db.add(
        SourceFile(
            project_id=proj.id,
            snapshot_id=snap.id,
            relative_path=".env",
            file_name=".env",
            extension="",
            language="Other",
            size_bytes=20,
            sha256_hash="b" * 64,
            is_binary=False,
            is_excluded=False,
            is_sensitive=True,
        )
    )
    audit = Audit(
        project_id=proj.id,
        user_id=user.id,
        snapshot_id=snap.id,
        status="completed",
        stage="completed",
        total_candidate_findings=3,
        total_findings=2,
        rejected_findings=1,
    )
    db.add(audit)
    db.flush()

    f1 = Finding(
        audit_id=audit.id,
        project_id=proj.id,
        snapshot_id=snap.id,
        fingerprint="fp_sqli_1",
        category="injection",
        title="SQL Injection <script>alert(1)</script>",
        severity="high",
        evidence_status="evidence_supported",
        confidence="high",
        relative_path="src/repo.ts",
        start_line=3,
        end_line=3,
        original_excerpt="const sql = 'SELECT * FROM t WHERE id=' + id;",
        root_cause="Unsanitized concatenation <b>bad</b>",
        agent_name="security",
    )
    f2 = Finding(
        audit_id=audit.id,
        project_id=proj.id,
        snapshot_id=snap.id,
        fingerprint="fp_env_1",
        category="secret_exposure",
        title="Sensitive env file",
        severity="critical",
        evidence_status="evidence_supported",
        confidence="high",
        relative_path=".env",
        start_line=1,
        end_line=1,
        original_excerpt="[REDACTED]",
        agent_name="scanner:accessguard_builtin",
    )
    db.add_all([f1, f2])
    db.commit()
    return user, proj, snap, audit, f1, f2


def test_summary_search_source_and_sensitive_restriction(db_session: Session, tmp_path: Path):
    user, _, _, audit, f1, f2 = _seed_audit(db_session, tmp_path)

    summary = get_audit_summary(db_session, audit)
    assert summary["total_findings"] == 2
    assert summary["by_severity"]["critical"] == 1
    assert summary["by_severity"]["high"] == 1
    assert "security score" in summary["disclaimer"].lower()

    # Search with SQL wildcard characters must be escaped
    rows, total = search_audit_findings(db_session, audit.id, q="100%")
    assert total == 0 and rows == []

    rows2, total2 = search_audit_findings(db_session, audit.id, sort_by="severity", sort_dir="asc", limit=1, offset=0)
    assert total2 == 2
    assert len(rows2) == 1
    assert rows2[0].severity == "critical"

    # Exact snapshot source slice works for normal file and blocks sensitive .env
    src = get_finding_source_slice(db_session, f1, str(tmp_path), context_lines=1)
    assert src["status"] == "ok"
    assert src["highlight_start"] == 2
    assert "SELECT * FROM t" in src["content"]

    env_src = get_finding_source_slice(db_session, f2, str(tmp_path))
    assert env_src["status"] == "restricted_sensitive"
    assert env_src["content"] is None

    # HTML report strictly escapes untrusted <script> tags
    html_bytes = generate_html_report(db_session, audit, user)
    html_text = html_bytes.decode("utf-8")
    assert "<script>alert(1)</script>" not in html_text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_text

    json_bytes = generate_json_report(db_session, audit, user)
    assert b"fp_sqli_1" in json_bytes


def test_triage_workflow_and_audit_comparison(db_session: Session, tmp_path: Path):
    from app.core.exceptions import AppException, ConflictError
    from app.services.audit_analytics import update_finding_triage

    user, proj, snap, audit1, f1, _ = _seed_audit(db_session, tmp_path, email="p6triage@example.com")

    # Reason required for dismissed
    try:
        update_finding_triage(db_session, f1, user, new_status="dismissed", reason="")
        assert False, "Expected AppException"
    except AppException as exc:
        assert exc.status_code == 422

    # Valid update increments triage_version
    updated = update_finding_triage(
        db_session, f1, user, new_status="dismissed", reason="False positive in test fixture", expected_version=1
    )
    assert updated.triage_status == "dismissed"
    assert updated.triage_version == 2
    assert updated.runtime_verification_status == "pending"  # Separate from triage!

    # Stale expected_version raises ConflictError
    try:
        update_finding_triage(db_session, updated, user, new_status="open", expected_version=1)
        assert False, "Expected ConflictError"
    except ConflictError:
        pass

    # Compare against second audit
    audit2 = Audit(project_id=proj.id, user_id=user.id, snapshot_id=snap.id, status="completed", stage="completed")
    db_session.add(audit2)
    db_session.flush()
    db_session.add(
        Finding(
            audit_id=audit2.id,
            project_id=proj.id,
            snapshot_id=snap.id,
            fingerprint="fp_sqli_1",  # Recurring
            category="injection",
            title="SQLi",
            severity="high",
            evidence_status="evidence_supported",
            confidence="high",
            relative_path="src/repo.ts",
            start_line=3,
            end_line=3,
            agent_name="security",
        )
    )
    db_session.add(
        Finding(
            audit_id=audit2.id,
            project_id=proj.id,
            snapshot_id=snap.id,
            fingerprint="fp_new_1",  # Newly detected
            category="edge_case",
            title="New null deref",
            severity="medium",
            evidence_status="suspected",
            confidence="medium",
            relative_path="src/repo.ts",
            start_line=4,
            end_line=4,
            agent_name="edge_case",
        )
    )
    db_session.commit()

    cmp_res = compare_audits(db_session, audit1, audit2)
    assert cmp_res["counts"] == {"newly_detected": 1, "recurring": 1, "not_detected": 1}


def test_phase6_cross_user_isolation(client: TestClient, db_session: Session, tmp_path: Path):
    _, _, _, audit, f1, _ = _seed_audit(db_session, tmp_path, email="p6owner@example.com")

    # Register & login second user
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "p6other@example.com", "username": "p6other", "password": "StrongPassword1!"},
    )
    assert r.status_code == 201
    r2 = client.post("/api/v1/auth/login", json={"email": "p6other@example.com", "password": "StrongPassword1!"})
    assert r2.status_code == 200

    for method, path, body in [
        ("GET", f"/api/v1/audits/{audit.id}/summary", None),
        ("GET", f"/api/v1/audits/{audit.id}/findings/search", None),
        ("GET", f"/api/v1/findings/{f1.id}/source", None),
        ("POST", f"/api/v1/findings/{f1.id}/triage", {"status": "acknowledged"}),
        ("GET", f"/api/v1/findings/{f1.id}/triage-history", None),
        ("GET", f"/api/v1/audits/{audit.id}/reports/json", None),
        ("GET", f"/api/v1/audits/{audit.id}/reports/html", None),
    ]:
        resp = client.request(method, path, json=body)
        assert resp.status_code == 403, f"Expected 403 for {method} {path}, got {resp.status_code}"


def test_1000_findings_aggregation_and_pagination_performance(db_session: Session, tmp_path: Path):
    user, proj, snap, audit, _, _ = _seed_audit(db_session, tmp_path, email="p6perf@example.com")
    severities = ["critical", "high", "medium", "low", "informational"]
    bulk = [
        Finding(
            audit_id=audit.id,
            project_id=proj.id,
            snapshot_id=snap.id,
            fingerprint=f"fp_bulk_{i}",
            category="logical_error" if i % 2 == 0 else "performance",
            title=f"Bulk finding #{i}",
            severity=severities[i % 5],
            evidence_status="suspected",
            confidence="medium",
            relative_path=f"src/mod_{i % 20}.ts",
            start_line=(i % 100) + 1,
            end_line=(i % 100) + 2,
            agent_name="bug_detection",
        )
        for i in range(1000)
    ]
    db_session.bulk_save_objects(bulk)
    db_session.commit()

    t0 = time.perf_counter()
    summary = get_audit_summary(db_session, audit)
    agg_ms = (time.perf_counter() - t0) * 1000
    assert summary["total_findings"] == 1002

    t1 = time.perf_counter()
    items, total = search_audit_findings(db_session, audit.id, severity="critical", limit=25, offset=0)
    page_ms = (time.perf_counter() - t1) * 1000
    assert total == 201
    assert len(items) == 25
    assert agg_ms < 2000 and page_ms < 2000
