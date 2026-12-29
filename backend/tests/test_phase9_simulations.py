"""Comprehensive Phase 9 functional, chaos fixture, security, and API ownership tests."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.ingestion import RepositorySnapshot
from app.models.intelligence import ApiEndpoint, CodeSymbol
from app.models.project import Project
from app.models.simulation import SimulationJob
from app.models.source_file import SourceFile
from app.models.user import User
from app.simulation.metrics.collector import RequestRecord, compute_percentile, summarize_phase_metrics
from app.simulation.policies.safety_policy import (
    detect_simulation_capabilities,
    is_forbidden_target,
    validate_experiment_policy,
)
from app.simulation.scenarios.registry import get_scenario, list_scenarios
from app.simulation.schemas.simulation import FaultParameters, StartSimulationRequest, WorkloadParameters
from app.simulation.services.dependency_discovery import discover_dependencies
from app.workers.simulation_tasks import execute_simulation_job
from tests.conftest import register_and_login


def _seed_snapshot(db: Session, email: str, username: str) -> tuple[User, Project, RepositorySnapshot]:
    u = User(email=email, username=username, password_hash="x", is_active=True)
    db.add(u)
    db.flush()
    p = Project(user_id=u.id, name=f"Proj-{username}")
    db.add(p)
    db.flush()
    s = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=p.id,
        source_type="zip",
        storage_ref="snapshots/p9",
        manifest_hash="1" * 64,
        status="completed",
    )
    db.add(s)
    db.flush()
    sf = SourceFile(
        project_id=p.id,
        snapshot_id=s.id,
        relative_path="src/PaymentService.java",
        file_name="PaymentService.java",
        extension=".java",
        language="Java",
        size_bytes=512,
        sha256_hash="2" * 64,
        is_binary=False,
        is_excluded=False,
    )
    db.add(sf)
    db.flush()
    db.add(
        CodeSymbol(
            project_id=p.id,
            snapshot_id=s.id,
            source_file_id=sf.id,
            relative_path="src/PaymentService.java",
            name="chargePayment",
            qualified_name="PaymentService.chargePayment",
            symbol_type="method",
            start_line=10,
            end_line=25,
            start_col=0,
            end_col=1,
            start_byte=0,
            end_byte=100,
        )
    )
    db.add(
        ApiEndpoint(
            snapshot_id=s.id,
            source_file_id=sf.id,
            framework="Spring Boot",
            http_method="POST",
            route_pattern="/api/payments/charge",
            handler_name="chargePayment",
            relative_path="src/PaymentService.java",
            start_line=10,
            end_line=25,
        )
    )
    db.commit()
    return u, p, s


def test_scenario_registry_and_capabilities_fail_closed():
    scenarios = list_scenarios()
    assert len(scenarios) == 14
    assert get_scenario("concurrent_requests") is not None
    assert get_scenario("nonexistent_scenario") is None

    caps = detect_simulation_capabilities()
    assert caps.trusted_fixture_enabled is True
    assert caps.untrusted_repository_enabled is False
    assert "gVisor" in caps.untrusted_reason


def test_safety_policy_blocks_forbidden_targets_and_untrusted_mode():
    for bad in (
        "accessguard-postgres",
        "accessguard-redis",
        "https://api.stripe.com/v1/charges",
        "http://localhost:8000",
        "127.0.0.1",
        "10.0.0.5",
        "fixture:ok;rm -rf /",
        "postgres",
        "redis",
    ):
        forbidden, _ = is_forbidden_target(bad)
        assert forbidden is True, f"Expected forbidden target: {bad}"

    ok_flag, _ = is_forbidden_target("fixture:inventory_race")
    assert ok_flag is False

    sc = get_scenario("concurrent_requests")
    # Missing explicit authorization
    unauth = StartSimulationRequest(scenario_type="concurrent_requests", authorized=False)
    allowed, verdict, _ = validate_experiment_policy(unauth, sc)
    assert allowed is False and verdict == "security_policy_blocked"

    # Untrusted repository mode must fail closed
    untrusted = StartSimulationRequest(
        scenario_type="concurrent_requests",
        execution_mode="untrusted_repository",
        authorized=True,
    )
    allowed2, verdict2, _ = validate_experiment_policy(untrusted, sc)
    assert allowed2 is False and verdict2 == "execution_unavailable"


def test_percentile_metrics_honest_sample_size():
    vals = [float(i) for i in range(1, 21)]
    assert compute_percentile(vals, 50) == 10.5
    assert compute_percentile([], 95) is None

    few = summarize_phase_metrics("fault", [RequestRecord("1", 200, True, 5.0)])
    assert few.tail_latency_reliable is False
    assert few.measurement_source == "measured"

    empty = summarize_phase_metrics("fault", [])
    assert empty.measurement_source == "unavailable"


def test_dependency_discovery_distinguishes_confirmed_from_inferred(db_session: Session):
    _, _, snap = _seed_snapshot(db_session, "dep@example.com", "depuser")
    deps = discover_dependencies(db_session, snap.id)
    assert any(d.kind == "payment" and d.confidence == "confirmed" for d in deps)


def _run_fixture(db: Session, u: User, p: Project, s: RepositorySnapshot, scenario: str, fixture_id: str) -> SimulationJob:
    req = StartSimulationRequest(
        scenario_type=scenario,
        execution_mode="trusted_fixture",
        authorized=True,
        target_identifier=f"fixture:{fixture_id}",
        fixture_id=fixture_id,
        fault_parameters=FaultParameters(duration_seconds=1.0),
        workload_parameters=WorkloadParameters(concurrency=6, total_requests=6),
    )
    job = SimulationJob(
        project_id=p.id,
        user_id=u.id,
        snapshot_id=s.id,
        scenario_type=scenario,
        execution_mode="trusted_fixture",
        fixture_id=fixture_id,
        target_identifier=req.target_identifier,
        config_json=req.model_dump(mode="json"),
        status="queued",
    )
    db.add(job)
    db.commit()
    res = execute_simulation_job(db, job.id)
    assert res is not None
    return res


def test_chaos_fixtures_expose_real_vulnerabilities_and_resilient_controls(db_session: Session):
    u, p, s = _seed_snapshot(db_session, "chaos@example.com", "chaosuser")

    # Vulnerable fixtures must detect violations / failures
    inv_vuln = _run_fixture(db_session, u, p, s, "concurrent_requests", "inventory_race")
    assert inv_vuln.verdict == "invariant_violation_detected"

    pay_vuln = _run_fixture(db_session, u, p, s, "duplicate_requests", "payment_no_idempotency")
    assert pay_vuln.verdict == "invariant_violation_detected"

    tx_vuln = _run_fixture(db_session, u, p, s, "partial_transaction_failure", "tx_partial_leak")
    assert tx_vuln.verdict == "invariant_violation_detected"

    api_vuln = _run_fixture(db_session, u, p, s, "http_timeout", "api_no_timeout")
    assert api_vuln.verdict == "invariant_violation_detected"

    base_fail = _run_fixture(db_session, u, p, s, "concurrent_requests", "baseline_broken_fixture")
    assert base_fail.verdict == "baseline_failed"

    rec_fail = _run_fixture(db_session, u, p, s, "db_connection_failure", "recovery_failed_fixture")
    assert rec_fail.verdict in {"invariant_violation_detected", "recovery_failed"}

    # Resilient fixtures must pass honestly (no invariant violations)
    inv_ok = _run_fixture(db_session, u, p, s, "concurrent_requests", "inventory_atomic")
    assert inv_ok.verdict == "graceful_degradation_observed"  # 1x 200 sold, 5x 409 out_of_stock, 0 oversells

    pay_ok = _run_fixture(db_session, u, p, s, "duplicate_requests", "payment_idempotent")
    assert pay_ok.verdict == "resilient_for_tested_scenario"

    tx_ok = _run_fixture(db_session, u, p, s, "partial_transaction_failure", "tx_atomic_rollback")
    assert tx_ok.verdict == "resilience_weakness_detected"  # Invariants conserved, 100% fault requests rolled back

    api_ok = _run_fixture(db_session, u, p, s, "http_timeout", "api_with_timeout")
    assert api_ok.verdict == "resilient_for_tested_scenario"

    cache_ok = _run_fixture(db_session, u, p, s, "cache_unavailable", "cache_outage_resilient")
    assert cache_ok.verdict == "resilient_for_tested_scenario"

    auth_ok = _run_fixture(db_session, u, p, s, "expired_auth_token", "auth_expired_token")
    assert auth_ok.verdict == "resilient_for_tested_scenario"

    worker_ok = _run_fixture(db_session, u, p, s, "worker_interruption", "worker_interruption_idempotent")
    assert worker_ok.verdict == "resilient_for_tested_scenario"


def test_simulation_api_ownership_and_policy_enforcement(client: TestClient, db_session: Session, monkeypatch):
    monkeypatch.setattr("app.api.v1.simulations.run_simulation_job_task.delay", lambda *_: type("R", (), {"id": "t1"})())

    # User 1 creates project & snapshot
    register_and_login(client, email="sim1@example.com", username="sim1_user", password="StrongPass123")
    proj_resp = client.post("/api/v1/projects", json={"name": "SimProj"})
    assert proj_resp.status_code == 201
    proj_id = uuid.UUID(proj_resp.json()["id"])

    snap = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=proj_id,
        source_type="zip",
        storage_ref="snapshots/api9",
        manifest_hash="3" * 64,
        status="completed",
    )
    db_session.add(snap)
    db_session.commit()

    caps = client.get("/api/v1/simulation/capabilities")
    assert caps.status_code == 200
    assert caps.json()["untrusted_repository_enabled"] is False

    plan_resp = client.post(f"/api/v1/snapshots/{snap.id}/simulation-plans", json={"use_llm": False})
    assert plan_resp.status_code == 201
    plan_id = plan_resp.json()["id"]

    # Unauthorized experiment rejected
    bad_unauth = client.post(
        f"/api/v1/simulation-plans/{plan_id}/experiments",
        json={"scenario_type": "concurrent_requests", "authorized": False},
    )
    assert bad_unauth.status_code == 400

    # Forbidden target rejected
    bad_target = client.post(
        f"/api/v1/simulation-plans/{plan_id}/experiments",
        json={
            "scenario_type": "db_connection_failure",
            "authorized": True,
            "target_identifier": "accessguard-postgres",
        },
    )
    assert bad_target.status_code == 400

    # Untrusted mode returns 503 fail-closed
    bad_mode = client.post(
        f"/api/v1/simulation-plans/{plan_id}/experiments",
        json={
            "scenario_type": "concurrent_requests",
            "execution_mode": "untrusted_repository",
            "authorized": True,
        },
    )
    assert bad_mode.status_code == 503

    # Unknown fixture_id rejected fail-fast with 400
    bad_fix = client.post(
        f"/api/v1/simulation-plans/{plan_id}/experiments",
        json={
            "scenario_type": "concurrent_requests",
            "authorized": True,
            "fixture_id": "nonexistent_fixture",
        },
    )
    assert bad_fix.status_code == 400

    # Valid authorized trusted_fixture queued idempotently
    ok = client.post(
        f"/api/v1/simulation-plans/{plan_id}/experiments",
        json={
            "scenario_type": "concurrent_requests",
            "authorized": True,
            "target_identifier": "fixture:inventory_race",
            "idempotency_key": "idem-exp-1",
        },
    )
    assert ok.status_code == 202
    sim_id = ok.json()["id"]

    # Retry rejected on queued (non-terminal) job
    assert client.post(f"/api/v1/simulations/{sim_id}/retry").status_code == 409

    dup = client.post(
        f"/api/v1/simulation-plans/{plan_id}/experiments",
        json={
            "scenario_type": "concurrent_requests",
            "authorized": True,
            "target_identifier": "fixture:inventory_race",
            "idempotency_key": "idem-exp-1",
        },
    )
    assert dup.status_code == 202
    assert dup.json()["id"] == sim_id

    # Cross-user access blocked
    client.post("/api/v1/auth/logout")
    register_and_login(client, email="sim2@example.com", username="sim2_user", password="StrongPass123")
    assert client.get(f"/api/v1/simulation-plans/{plan_id}").status_code == 403
    assert client.get(f"/api/v1/simulations/{sim_id}").status_code == 403
    assert client.post(f"/api/v1/simulations/{sim_id}/cancel").status_code == 403
