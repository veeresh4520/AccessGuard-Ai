"""Phase 8 tests: security policy fail-closed, Docker flags, XXE-safe XML parser, Jest/Vitest parser, comparator verdicts, ANSI log sanitizer, authorization gate, and cross-user 403 isolation."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.audit import Audit, Finding
from app.models.ingestion import RepositorySnapshot
from app.models.patch import Patch, PatchGenerationJob
from app.models.project import Project
from app.models.user import User
from app.models.verification import VerificationJob
from app.verification.comparator import compare_and_decide
from app.verification.parsers import ParsedTestCase, parse_jest_or_vitest_json, parse_junit_xml
from app.verification.policies import ResourceLimits, SandboxSecurityPolicy, detect_build_environment
from app.verification.sandbox import get_sandbox_provider, sanitize_logs
from app.workers.verification_tasks import execute_verification_job


def test_security_policy_fails_closed_for_untrusted_mode():
    policy = SandboxSecurityPolicy()
    ok, reason = policy.validate_for_mode("untrusted_repository", has_strong_isolation=False)
    assert ok is False
    assert "gVisor" in reason or "microVM" in reason

    flags = policy.docker_flags(ResourceLimits())
    for required in ("--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit"):
        assert required in flags
    assert "--privileged" not in flags


def test_parsers_block_xxe_and_normalize_results():
    xxe = '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><testsuite><testcase name="a"/></testsuite>'
    assert parse_junit_xml(xxe) == []

    junit = """<testsuite name="BankTest">
      <testcase name="testNegativeWithdraw"><failure type="AssertionError" message="Expected exception"/></testcase>
      <testcase name="testValidWithdraw" time="0.012"/>
    </testsuite>"""
    parsed = parse_junit_xml(junit)
    assert len(parsed) == 2
    assert parsed[0].status == "failed"
    assert parsed[1].status == "passed"

    jest_raw = '{"testResults":[{"name":"auth.spec.ts","assertionResults":[{"title":"rejects bad token","status":"failed","duration":5,"failureMessages":["boom"]}]}]}'
    jp = parse_jest_or_vitest_json(jest_raw)
    assert len(jp) == 1 and jp[0].status == "failed"


def test_deterministic_comparator_verdicts():
    orig = [ParsedTestCase("S", "target", "failed"), ParsedTestCase("S", "reg", "passed")]
    fixed = [ParsedTestCase("S", "target", "passed"), ParsedTestCase("S", "reg", "passed")]
    regressed = [ParsedTestCase("S", "target", "passed"), ParsedTestCase("S", "reg", "failed")]

    assert compare_and_decide(baseline_build_status="passed", patched_build_status="passed", baseline_tests=orig, patched_tests=fixed, target_test_names={"target"}).verdict == "verified_for_tested_scenarios"
    assert compare_and_decide(baseline_build_status="passed", patched_build_status="passed", baseline_tests=orig, patched_tests=regressed, target_test_names={"target"}).verdict == "regression_detected"
    assert compare_and_decide(baseline_build_status="passed", patched_build_status="failed", baseline_tests=orig, patched_tests=[], target_test_names={"target"}).verdict == "fix_failed"
    assert compare_and_decide(baseline_build_status="passed", patched_build_status="passed", baseline_tests=[ParsedTestCase("S", "target", "passed")], patched_tests=fixed, target_test_names={"target"}).verdict == "original_failure_not_reproduced"
    assert compare_and_decide(baseline_build_status="passed", patched_build_status="passed", baseline_tests=[], patched_tests=[], target_test_names=set()).verdict == "build_passed_only"
    assert compare_and_decide(baseline_build_status="not_run", patched_build_status="not_run", baseline_tests=[], patched_tests=[], target_test_names=set(), infra_unavailable=True).verdict == "execution_unavailable"


def test_sanitize_logs_and_detect_env():
    assert "\x1b[" not in sanitize_logs("\x1b[31mERROR\x1b[0m text")
    assert len(sanitize_logs("a" * 200, max_bytes=50)) < 100
    assert detect_build_environment({"pom.xml"}).env_id == "java-maven-junit"  # type: ignore[union-attr]
    assert detect_build_environment({"package.json", "vitest.config.ts"}).env_id == "node-vitest"  # type: ignore[union-attr]
    assert detect_build_environment({"README.md"}) is None


def test_untrusted_worker_fail_closed_and_api_isolation(client: TestClient, db_session: Session):
    u1 = User(email="p8a@example.com", username="p8a", password_hash="x", is_active=True)
    db_session.add(u1)
    db_session.flush()
    proj = Project(user_id=u1.id, name="P8")
    db_session.add(proj)
    db_session.flush()
    snap = RepositorySnapshot(id=uuid.uuid4(), project_id=proj.id, source_type="zip", storage_ref="s", manifest_hash="0" * 64, status="completed")
    db_session.add(snap)
    db_session.flush()
    audit = Audit(project_id=proj.id, user_id=u1.id, snapshot_id=snap.id, status="completed", stage="completed")
    db_session.add(audit)
    db_session.flush()
    finding = Finding(audit_id=audit.id, project_id=proj.id, snapshot_id=snap.id, fingerprint="fp8", category="bug", title="t", severity="high", evidence_status="suspected", confidence="high", relative_path="a.ts", start_line=1, end_line=1, agent_name="bug_detection")
    db_session.add(finding)
    db_session.flush()
    pjob = PatchGenerationJob(project_id=proj.id, user_id=u1.id, audit_id=audit.id, finding_id=finding.id, snapshot_id=snap.id, status="completed")
    db_session.add(pjob)
    db_session.flush()
    patch = Patch(patch_job_id=pjob.id, finding_id=finding.id, project_id=proj.id, snapshot_id=snap.id, version_number=1)
    db_session.add(patch)
    db_session.flush()
    vjob = VerificationJob(project_id=proj.id, user_id=u1.id, snapshot_id=snap.id, finding_id=finding.id, patch_id=patch.id, execution_mode="untrusted_repository", status="queued")
    db_session.add(vjob)
    db_session.commit()

    # Worker MUST fail closed to execution_unavailable (never silent Docker fallback!)
    finished = execute_verification_job(db_session, vjob.id, sandbox_provider_override=get_sandbox_provider("untrusted_repository"))
    assert finished is not None
    assert finished.verdict == "execution_unavailable"

    # Cross-user 403 isolation & explicit authorization required
    client.post("/api/v1/auth/register", json={"email": "p8b@example.com", "username": "p8b", "password": "StrongPassword1!"})
    client.post("/api/v1/auth/login", json={"email": "p8b@example.com", "password": "StrongPassword1!"})
    for method, path, body in [
        ("POST", f"/api/v1/patches/{patch.id}/verifications", {"authorized": True}),
        ("GET", f"/api/v1/patches/{patch.id}/verifications", None),
        ("GET", f"/api/v1/verifications/{vjob.id}", None),
        ("GET", f"/api/v1/verifications/{vjob.id}/comparison", None),
        ("POST", f"/api/v1/verifications/{vjob.id}/cancel", None),
    ]:
        resp = client.request(method, path, json=body)
        assert resp.status_code == 403, f"Expected 403 for {method} {path}, got {resp.status_code}"
