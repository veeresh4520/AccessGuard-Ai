"""REST API endpoints for Phase 11 Interactive Architecture & Dependency Intelligence."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.architecture import ARCHITECTURE_ANALYSIS_VERSION
from app.architecture.algorithms.graph_ops import (
    bounded_bfs,
    bounded_shortest_path,
    compute_change_impact,
    compute_sccs,
    detect_bounded_cycles,
)
from app.architecture.comparison.diff import compare_architecture_snapshots
from app.architecture.exporters.diagram_exporter import export_json, export_mermaid_flowchart
from app.architecture.graphs.builder import build_multidigraph_from_records, build_snapshot_architecture_graph
from app.architecture.metrics.calculator import compute_architecture_metrics
from app.architecture.rules.rule_engine import evaluate_architecture_rules
from app.architecture.schemas.architecture import (
    ArchitectureEdgeSchema,
    ArchitectureNodeSchema,
    CompareArchitecturesRequest,
    CreateArchitectureAnalysisRequest,
)
from app.auth.dependencies import get_current_user
from app.database.session import get_db
from app.models.architecture import ArchitectureAnalysis, ArchitectureComparison
from app.models.ingestion import RepositorySnapshot
from app.models.project import Project
from app.models.user import User

router = APIRouter(tags=["architecture"])


def _verify_snapshot_owner(db: Session, snapshot_id: uuid.UUID, user: User) -> tuple[RepositorySnapshot, Project]:
    snap = db.get(RepositorySnapshot, snapshot_id)
    if snap is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Snapshot not found.")
    proj = db.get(Project, snap.project_id)
    if proj is None or proj.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this snapshot.")
    return snap, proj


def _verify_analysis_owner(db: Session, analysis_id: uuid.UUID, user: User) -> ArchitectureAnalysis:
    a = db.get(ArchitectureAnalysis, analysis_id)
    if a is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Architecture analysis not found.")
    if a.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this analysis.")
    return a


def _reconstruct_graph(a: ArchitectureAnalysis):
    nodes = [ArchitectureNodeSchema(**n) for n in a.nodes_json]
    edges = [ArchitectureEdgeSchema(**e) for e in a.edges_json]
    return build_multidigraph_from_records(nodes, edges, exclude_containment=False)


def _serialize_summary(a: ArchitectureAnalysis) -> dict:
    return {
        "id": str(a.id),
        "project_id": str(a.project_id),
        "snapshot_id": str(a.snapshot_id),
        "analysis_version": a.analysis_version,
        "status": a.status,
        "node_count": a.node_count,
        "edge_count": a.edge_count,
        "cycle_count": a.cycle_count,
        "scc_count": a.scc_count,
        "violation_count": a.violation_count,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.post("/snapshots/{snapshot_id}/architecture-analyses", status_code=status.HTTP_201_CREATED)
def create_architecture_analysis(
    snapshot_id: uuid.UUID,
    payload: CreateArchitectureAnalysisRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    snap, proj = _verify_snapshot_owner(db, snapshot_id, current_user)
    nodes, edges, graph = build_snapshot_architecture_graph(
        db,
        snap.id,
        layer_overrides=payload.layer_overrides,
        max_nodes=payload.max_nodes,
    )
    rules = payload.rules if payload.rules else None
    violations = evaluate_architecture_rules(graph, rules)
    cycles = detect_bounded_cycles(graph)
    sccs = compute_sccs(graph)
    metrics = compute_architecture_metrics(graph, layer_violation_count=len(violations))

    # Populate node metrics onto serialized nodes
    for n in nodes:
        nm = metrics.per_node_metrics.get(n.node_id) or {}
        n.fan_in = int(nm.get("fan_in", 0))
        n.fan_out = int(nm.get("fan_out", 0))
        n.instability = nm.get("instability")

    rec = ArchitectureAnalysis(
        project_id=proj.id,
        user_id=current_user.id,
        snapshot_id=snap.id,
        analysis_version=ARCHITECTURE_ANALYSIS_VERSION,
        status="completed",
        node_count=metrics.node_count,
        edge_count=metrics.edge_count,
        cycle_count=len(cycles),
        scc_count=len(sccs),
        violation_count=len(violations),
        nodes_json=[n.model_dump() for n in nodes],
        edges_json=[e.model_dump() for e in edges],
        cycles_json=[c.model_dump() for c in cycles],
        sccs_json=[s.model_dump() for s in sccs],
        violations_json=[v.model_dump() for v in violations],
        metrics_json=metrics.model_dump(),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return _serialize_summary(rec)


@router.get("/architecture/{analysis_id}")
def get_architecture_analysis(
    analysis_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _serialize_summary(_verify_analysis_owner(db, analysis_id, current_user))


@router.get("/architecture/{analysis_id}/graph")
def get_architecture_graph(
    analysis_id: uuid.UUID,
    layer: str | None = Query(default=None),
    node_type: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _verify_analysis_owner(db, analysis_id, current_user)
    nodes = [
        n
        for n in a.nodes_json
        if (layer is None or n.get("layer") == layer) and (node_type is None or n.get("node_type") == node_type)
    ][:limit]
    allowed = {n["node_id"] for n in nodes}
    edges = [e for e in a.edges_json if e["source_id"] in allowed and e["target_id"] in allowed]
    return {"analysis_id": str(a.id), "nodes": nodes, "edges": edges}


@router.get("/architecture/{analysis_id}/nodes/{node_id:path}")
def get_architecture_node(
    analysis_id: uuid.UUID,
    node_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _verify_analysis_owner(db, analysis_id, current_user)
    for n in a.nodes_json:
        if n["node_id"] == node_id:
            return {"analysis_id": str(a.id), "node": n}
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found.")


@router.get("/architecture/{analysis_id}/dependencies")
def get_node_dependencies(
    analysis_id: uuid.UUID,
    node_id: str = Query(...),
    direction: str = Query(default="forward", pattern="^(forward|reverse)$"),
    max_depth: int = Query(default=2, ge=1, le=5),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _verify_analysis_owner(db, analysis_id, current_user)
    g = _reconstruct_graph(a)
    if node_id not in g:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found in architecture graph.")
    deps = bounded_bfs(g, node_id, reverse=(direction == "reverse"), max_depth=max_depth)
    return {"analysis_id": str(a.id), "node_id": node_id, "direction": direction, "dependencies": deps}


@router.get("/architecture/{analysis_id}/impact")
def get_change_impact(
    analysis_id: uuid.UUID,
    node_id: str = Query(...),
    max_depth: int = Query(default=3, ge=1, le=5),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _verify_analysis_owner(db, analysis_id, current_user)
    g = _reconstruct_graph(a)
    if node_id not in g:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found in architecture graph.")
    return compute_change_impact(g, node_id, max_depth=max_depth).model_dump()


@router.get("/architecture/{analysis_id}/cycles")
def get_cycles(
    analysis_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _verify_analysis_owner(db, analysis_id, current_user)
    return {"analysis_id": str(a.id), "cycles": a.cycles_json, "sccs": a.sccs_json}


@router.get("/architecture/{analysis_id}/metrics")
def get_metrics(
    analysis_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _verify_analysis_owner(db, analysis_id, current_user)
    return {"analysis_id": str(a.id), "metrics": a.metrics_json}


@router.get("/architecture/{analysis_id}/violations")
def get_violations(
    analysis_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _verify_analysis_owner(db, analysis_id, current_user)
    return {"analysis_id": str(a.id), "violations": a.violations_json}


@router.get("/architecture/{analysis_id}/paths")
def get_shortest_path(
    analysis_id: uuid.UUID,
    source: str = Query(...),
    target: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _verify_analysis_owner(db, analysis_id, current_user)
    g = _reconstruct_graph(a)
    path = bounded_shortest_path(g, source, target)
    return {"analysis_id": str(a.id), "source": source, "target": target, "path": path, "found": bool(path)}


@router.post("/architecture/comparisons", status_code=status.HTTP_201_CREATED)
def compare_architectures(
    payload: CompareArchitecturesRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    base_snap, base_proj = _verify_snapshot_owner(db, payload.base_snapshot_id, current_user)
    head_snap, head_proj = _verify_snapshot_owner(db, payload.head_snapshot_id, current_user)
    if base_proj.id != head_proj.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Snapshots must belong to the same project.",
        )
    _, _, g_base = build_snapshot_architecture_graph(db, base_snap.id)
    _, _, g_head = build_snapshot_architecture_graph(db, head_snap.id)
    diff = compare_architecture_snapshots(g_base, g_head)
    comp = ArchitectureComparison(
        project_id=base_proj.id,
        user_id=current_user.id,
        base_snapshot_id=base_snap.id,
        head_snapshot_id=head_snap.id,
        diff_json=diff,
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return {"id": str(comp.id), "diff": diff}


@router.get("/architecture/{analysis_id}/export")
def export_architecture(
    analysis_id: uuid.UUID,
    format: str = Query(default="mermaid", pattern="^(mermaid|json)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = _verify_analysis_owner(db, analysis_id, current_user)
    g = _reconstruct_graph(a)
    if format == "mermaid":
        return PlainTextResponse(export_mermaid_flowchart(g), media_type="text/plain; charset=utf-8")
    return export_json(g)
