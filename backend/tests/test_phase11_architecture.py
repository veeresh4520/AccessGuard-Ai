"""Comprehensive Phase 11 graph algorithm, rule, exporter, benchmark, and API tests."""

from __future__ import annotations

import time
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.architecture.algorithms.graph_ops import (
    bounded_bfs,
    bounded_shortest_path,
    compute_change_impact,
    compute_condensation_order,
    compute_sccs,
    detect_bounded_cycles,
)
from app.architecture.classifiers.layer_classifier import classify_layer
from app.architecture.comparison.diff import compare_architecture_snapshots
from app.architecture.exporters.diagram_exporter import export_mermaid_flowchart
from app.architecture.graphs.builder import build_multidigraph_from_records
from app.architecture.metrics.calculator import compute_architecture_metrics
from app.architecture.rules.rule_engine import evaluate_architecture_rules
from app.architecture.schemas.architecture import ArchitectureEdgeSchema, ArchitectureNodeSchema
from app.models.ingestion import RepositorySnapshot
from app.models.intelligence import ApiEndpoint, CodeRelationship
from app.models.source_file import SourceFile
from tests.conftest import register_and_login


def _make_graph(node_specs: list[tuple[str, str, str]], edge_specs: list[tuple[str, str, str]]):
    nodes = [
        ArchitectureNodeSchema(
            node_id=nid,
            node_type="file",
            display_name=nid,
            qualified_name=nid,
            layer=layer,  # type: ignore[arg-type]
            module=mod,
        )
        for nid, layer, mod in node_specs
    ]
    edges = [
        ArchitectureEdgeSchema(source_id=u, target_id=v, relationship_type=rt)  # type: ignore[arg-type]
        for u, v, rt in edge_specs
    ]
    return build_multidigraph_from_records(nodes, edges)


def test_dag_topo_sort_shortest_path_and_impact():
    g = _make_graph(
        [("A", "api", "m1"), ("B", "service", "m1"), ("C", "service", "m2"), ("D", "repository", "m2")],
        [("A", "B", "CALLS"), ("A", "C", "CALLS"), ("B", "D", "CALLS"), ("C", "D", "CALLS")],
    )
    is_dag, order = compute_condensation_order(g)
    assert is_dag is True
    assert order.index("A") < order.index("D")
    assert bounded_shortest_path(g, "A", "D") in (["A", "B", "D"], ["A", "C", "D"])
    assert bounded_shortest_path(g, "D", "A") == []

    impact = compute_change_impact(g, "D", max_depth=3)
    assert set(impact.direct_dependents) == {"B", "C"}
    assert impact.indirect_dependents == ["A"]
    assert bounded_bfs(g, "A", max_depth=1) == {"B": 1, "C": 1}


def test_cycles_sccs_self_loop_and_condensation():
    g = _make_graph(
        [("A", "service", "m1"), ("B", "service", "m1"), ("C", "service", "m2"), ("D", "service", "m2")],
        [("A", "B", "IMPORTS"), ("B", "A", "IMPORTS"), ("B", "C", "CALLS"), ("C", "C", "CALLS")],
    )
    sccs = compute_sccs(g)
    assert len(sccs) == 2
    assert any(s.members == ["A", "B"] for s in sccs)
    assert any(s.members == ["C"] and s.has_self_loop for s in sccs)

    cycles = detect_bounded_cycles(g)
    assert len(cycles) == 2
    is_dag, cond_order = compute_condensation_order(g)
    assert is_dag is False
    assert any("SCC[" in item for item in cond_order)


def test_layer_classifier_rules_and_metrics():
    assert classify_layer("backend/app/api/v1/orders.py") == "api"
    assert classify_layer("backend/app/models/user.py") == "persistence"
    assert classify_layer("backend/tests/test_orders.py") == "testing"
    assert classify_layer("misc/helper.txt") == "unknown"

    g = _make_graph(
        [("ctrl", "api", "m1"), ("model", "persistence", "m1")],
        [("ctrl", "model", "IMPORTS")],
    )
    violations = evaluate_architecture_rules(g)
    assert len(violations) == 1
    assert violations[0].rule_id == "layer-api-no-persistence"

    metrics = compute_architecture_metrics(g, layer_violation_count=len(violations))
    assert metrics.layer_violation_count == 1
    assert metrics.per_node_metrics["ctrl"]["instability"] == 1.0
    assert metrics.per_node_metrics["model"]["instability"] == 0.0


def test_mermaid_export_sanitizes_injection_and_diff_works():
    g1 = _make_graph([("a", "api", "m1"), ("b", "service", "m1")], [("a", "b", "CALLS")])
    g1.nodes["a"]["display_name"] = 'Bad"<script>alert(1)</script>[x]'
    mermaid = export_mermaid_flowchart(g1)
    assert "<script>" not in mermaid
    assert mermaid.startswith("flowchart LR")

    g2 = _make_graph([("a", "api", "m1"), ("b", "service", "m1"), ("c", "repository", "m2")], [("a", "b", "CALLS"), ("b", "c", "CALLS")])
    diff = compare_architecture_snapshots(g1, g2)
    assert diff["added_nodes"] == ["c"]
    assert diff["node_count_delta"] == 1
    assert diff["edge_count_delta"] == 1


def test_large_graph_performance_benchmark():
    nodes = [(f"n{i}", "service", f"m{i % 10}") for i in range(500)]
    edges = [(f"n{i}", f"n{i + 1}", "IMPORTS") for i in range(499)]
    g = _make_graph(nodes, edges)
    t0 = time.perf_counter()
    metrics = compute_architecture_metrics(g)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert metrics.node_count == 500
    assert metrics.is_dag is True
    assert elapsed_ms < 2000  # Sanity budget on local machine


def test_architecture_api_end_to_end_and_ownership(client: TestClient, db_session: Session):
    register_and_login(client, email="arch1@example.com", username="arch1_user", password="StrongPass123")
    proj_id = uuid.UUID(client.post("/api/v1/projects", json={"name": "ArchProj"}).json()["id"])

    snap = RepositorySnapshot(
        id=uuid.uuid4(),
        project_id=proj_id,
        source_type="zip",
        storage_ref="snapshots/arch1",
        manifest_hash="7" * 64,
        status="completed",
    )
    db_session.add(snap)
    db_session.flush()
    sf1 = SourceFile(
        project_id=proj_id,
        snapshot_id=snap.id,
        relative_path="backend/app/api/orders.py",
        file_name="orders.py",
        extension=".py",
        language="Python",
        size_bytes=120,
        sha256_hash="8" * 64,
        is_binary=False,
        is_excluded=False,
    )
    sf2 = SourceFile(
        project_id=proj_id,
        snapshot_id=snap.id,
        relative_path="backend/app/models/order.py",
        file_name="order.py",
        extension=".py",
        language="Python",
        size_bytes=120,
        sha256_hash="9" * 64,
        is_binary=False,
        is_excluded=False,
    )
    db_session.add_all([sf1, sf2])
    db_session.flush()
    db_session.add(
        ApiEndpoint(
            snapshot_id=snap.id,
            source_file_id=sf1.id,
            framework="FastAPI",
            http_method="POST",
            route_pattern="/orders",
            handler_name="create_order",
            relative_path="backend/app/api/orders.py",
            start_line=1,
            end_line=10,
        )
    )
    db_session.add(
        CodeRelationship(
            snapshot_id=snap.id,
            source_node_id="s1",
            source_node_type="file",
            source_label="orders.py",
            target_node_type="file",
            target_label="backend/app/models/order.py",
            relationship_type="imports",
            resolution_status="complete",
            relative_path="backend/app/api/orders.py",
            start_line=1,
            end_line=1,
        )
    )
    db_session.commit()

    res = client.post(f"/api/v1/snapshots/{snap.id}/architecture-analyses", json={})
    assert res.status_code == 201
    aid = res.json()["id"]
    assert res.json()["violation_count"] == 1

    assert client.get(f"/api/v1/architecture/{aid}/export?format=mermaid").status_code == 200
    assert client.get(f"/api/v1/architecture/{aid}/violations").json()["violations"]
    impact = client.get(f"/api/v1/architecture/{aid}/impact?node_id=file:backend/app/models/order.py")
    assert impact.status_code == 200
    assert "file:backend/app/api/orders.py" in impact.json()["direct_dependents"]

    # Cross-user isolation
    client.post("/api/v1/auth/logout")
    register_and_login(client, email="arch2@example.com", username="arch2_user", password="StrongPass123")
    assert client.get(f"/api/v1/architecture/{aid}").status_code == 403
    assert client.get(f"/api/v1/architecture/{aid}/graph").status_code == 403
    assert client.get(f"/api/v1/architecture/{aid}/export?format=mermaid").status_code == 403
