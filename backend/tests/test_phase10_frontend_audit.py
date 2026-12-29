"""Comprehensive Phase 10 functional, negative-control, security, and API ownership tests."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.frontend_audit.discovery.framework_detector import detect_frontend_framework
from app.frontend_audit.discovery.route_discovery import discover_static_routes
from app.frontend_audit.fixtures.synthetic_frontends import get_frontend_fixture
from app.frontend_audit.policies.security_policy import (
    detect_frontend_audit_capabilities,
    validate_approved_origin,
    validate_frontend_audit_policy,
)
from app.frontend_audit.scanners.html_a11y_scanner import deduplicate_frontend_findings, scan_html_document
from app.frontend_audit.schemas.frontend_audit import CreateFrontendAuditRequest
from app.models.ingestion import RepositorySnapshot
from app.models.project import Project
from app.models.source_file import SourceFile
from app.models.user import User
from app.workers.frontend_audit_tasks import execute_frontend_audit_job
from tests.conftest import register_and_login


def _seed_next_snapshot(db: Session, email: str, username: str) -> tuple[User, Project, RepositorySnapshot]:
    u = User(email=email, username=username, password_hash="x", is_active=True)
    db.add(u)
    db.flush()
    p = Project(user_id=u.id, name=f"Next-{username}")
    db.add(p)
    db.flush()
    s = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=p.id,
        source_type="zip",
        storage_ref="snapshots/p10",
        manifest_hash="4" * 64,
        status="completed",
    )
    db.add(s)
    db.flush()
    for rel in (
        "next.config.ts",
        "tailwind.config.ts",
        "app/layout.tsx",
        "app/page.tsx",
        "app/(auth)/login/page.tsx",
        "app/issues/[issueId]/page.tsx",
    ):
        db.add(
            SourceFile(
                project_id=p.id,
                snapshot_id=s.id,
                relative_path=rel,
                file_name=rel.split("/")[-1],
                extension=".tsx" if rel.endswith(".tsx") else ".ts",
                language="TypeScript",
                size_bytes=256,
                sha256_hash="5" * 64,
                is_binary=False,
                is_excluded=False,
            )
        )
    db.commit()
    return u, p, s


def test_security_policy_blocks_external_origins_untrusted_mode_and_unauth_screenshots():
    caps = detect_frontend_audit_capabilities()
    assert caps.untrusted_repository_enabled is False
    assert caps.visual_ai_available is False

    for bad_origin in (
        "https://example.com",
        "http://localhost:3000",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "fixture://ok;rm -rf /",
        "fixture://accessguard-postgres",
    ):
        ok, _ = validate_approved_origin(bad_origin)
        assert ok is False, f"Expected blocked origin: {bad_origin}"

    assert validate_approved_origin("fixture://a11y_buggy_form")[0] is True

    # Missing explicit authorization
    r_unauth = CreateFrontendAuditRequest(authorized=False)
    allowed, status_ov, _ = validate_frontend_audit_policy(r_unauth)
    assert allowed is False and status_ov == "security_policy_blocked"

    # Untrusted mode fail-closed
    r_untrusted = CreateFrontendAuditRequest(execution_mode="untrusted_repository", authorized=True)
    allowed2, status_ov2, _ = validate_frontend_audit_policy(r_untrusted)
    assert allowed2 is False and status_ov2 == "execution_unavailable"

    # Unknown fixture rejected
    r_bad_fix = CreateFrontendAuditRequest(authorized=True, fixture_id="unknown_fixture")
    allowed3, status_ov3, _ = validate_frontend_audit_policy(r_bad_fix)
    assert allowed3 is False and status_ov3 == "unsupported"

    # Screenshot transfer requires explicit flag
    r_vis = CreateFrontendAuditRequest(authorized=True, enable_visual_ai=True, allow_external_screenshot_transfer=False)
    allowed4, status_ov4, _ = validate_frontend_audit_policy(r_vis)
    assert allowed4 is False and status_ov4 == "security_policy_blocked"


def test_framework_and_route_discovery(db_session: Session):
    _, _, snap = _seed_next_snapshot(db_session, "fw@example.com", "fwuser")
    fw = detect_frontend_framework(db_session, snap.id)
    assert fw.framework == "Next.js"
    assert fw.supported is True
    assert "Tailwind CSS" in fw.styling_systems

    routes = discover_static_routes(db_session, snap.id)
    by_path = {r.route_path: r for r in routes}
    assert "/" in by_path and by_path["/"].status == "discovered"
    assert "/login" in by_path
    assert "/issues/[issueId]" in by_path and by_path["/issues/[issueId]"].status == "skipped"


def test_html_scanner_detects_real_bugs_and_respects_negative_controls():
    buggy = get_frontend_fixture("a11y_buggy_form")
    assert buggy is not None
    findings = scan_html_document(
        buggy["pages"][0]["html"],
        route="/login",
        source_path="public/login.html",
        known_routes=buggy["known_routes"],
    )
    rules = {f.rule_id for f in findings}
    assert {"img-alt", "label", "button-name", "aria-roles", "duplicate-id"}.issubset(rules)

    # Clean negative control -> 0 findings
    clean = get_frontend_fixture("a11y_clean_form")
    assert clean is not None
    clean_findings = scan_html_document(
        clean["pages"][0]["html"],
        route="/login",
        source_path="public/login.html",
        known_routes=clean["known_routes"],
    )
    assert clean_findings == []

    # Responsive overflow vs intentional scroll container
    ov_bug = get_frontend_fixture("responsive_overflow_bug")
    assert any(f.rule_id == "horizontal-overflow" for f in scan_html_document(ov_bug["pages"][0]["html"]))

    ov_ok = get_frontend_fixture("responsive_scroll_container_ok")
    assert scan_html_document(ov_ok["pages"][0]["html"]) == []

    # Broken internal link
    nav = get_frontend_fixture("broken_nav_app")
    nav_findings = scan_html_document(nav["pages"][0]["html"], known_routes=nav["known_routes"])
    assert len(nav_findings) == 1 and nav_findings[0].rule_id == "broken-internal-link"


def test_deduplication_merges_same_component_across_viewports():
    buggy = get_frontend_fixture("a11y_buggy_form")
    f1 = scan_html_document(buggy["pages"][0]["html"], route="/login", source_path="login.html", viewport="mobile-375")
    f2 = scan_html_document(buggy["pages"][0]["html"], route="/login", source_path="login.html", viewport="desktop-1440")
    deduped = deduplicate_frontend_findings(f1 + f2)
    assert len(deduped) == len(f1)
    assert all("mobile-375" in d.affected_viewports and "desktop-1440" in d.affected_viewports for d in deduped)


def test_frontend_audit_worker_and_api_ownership(client: TestClient, db_session: Session, monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.frontend_audits.run_frontend_audit_job_task.delay",
        lambda *_: type("R", (), {"id": "fa1"})(),
    )

    register_and_login(client, email="fa1@example.com", username="fa1_user", password="StrongPass123")
    proj_resp = client.post("/api/v1/projects", json={"name": "FAProj"})
    assert proj_resp.status_code == 201
    proj_id = uuid.UUID(proj_resp.json()["id"])

    snap = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=proj_id,
        source_type="zip",
        storage_ref="snapshots/fa1",
        manifest_hash="6" * 64,
        status="completed",
    )
    db_session.add(snap)
    db_session.commit()

    caps = client.get("/api/v1/frontend-audit/capabilities")
    assert caps.status_code == 200
    assert caps.json()["untrusted_repository_enabled"] is False

    # Rejected without authorization
    assert (
        client.post(f"/api/v1/snapshots/{snap.id}/frontend-audits", json={"authorized": False}).status_code == 400
    )

    # Untrusted mode fail-closed 503
    assert (
        client.post(
            f"/api/v1/snapshots/{snap.id}/frontend-audits",
            json={"authorized": True, "execution_mode": "untrusted_repository"},
        ).status_code
        == 503
    )

    # Valid authorized audit
    resp = client.post(
        f"/api/v1/snapshots/{snap.id}/frontend-audits",
        json={"authorized": True, "fixture_id": "a11y_buggy_form", "idempotency_key": "fa-idem-1"},
    )
    assert resp.status_code == 202
    audit_id = uuid.UUID(resp.json()["id"])

    # Idempotent replay returns same id
    dup = client.post(
        f"/api/v1/snapshots/{snap.id}/frontend-audits",
        json={"authorized": True, "fixture_id": "a11y_buggy_form", "idempotency_key": "fa-idem-1"},
    )
    assert dup.json()["id"] == str(audit_id)

    # Execute worker directly
    finished = execute_frontend_audit_job(db_session, audit_id)
    assert finished is not None
    assert finished.status == "completed"
    assert finished.total_findings >= 5
    assert client.get(f"/api/v1/frontend-audits/{audit_id}/accessibility").json()["violations"]

    # Non-terminal / already completed retry rejected
    assert client.post(f"/api/v1/frontend-audits/{audit_id}/retry").status_code == 409

    # Cross-user isolation
    client.post("/api/v1/auth/logout")
    register_and_login(client, email="fa2@example.com", username="fa2_user", password="StrongPass123")
    assert client.get(f"/api/v1/frontend-audits/{audit_id}").status_code == 403
    assert client.get(f"/api/v1/frontend-audits/{audit_id}/findings").status_code == 403
    assert client.post(f"/api/v1/frontend-audits/{audit_id}/cancel").status_code == 403
