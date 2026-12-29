"""Deterministic architectural metrics (fan-in, fan-out, instability, coupling)."""

from __future__ import annotations

import networkx as nx

from app.architecture.algorithms.graph_ops import compute_condensation_order, compute_sccs, detect_bounded_cycles
from app.architecture.schemas.architecture import ArchitectureMetricsSummary


def compute_architecture_metrics(
    graph: nx.MultiDiGraph,
    *,
    layer_violation_count: int = 0,
) -> ArchitectureMetricsSummary:
    # Build dependency-only projection (exclude BELONGS_TO containment edges)
    dg = nx.DiGraph()
    for n, data in graph.nodes(data=True):
        dg.add_node(n, **data)
    unresolved = 0
    cross_module = 0
    for u, v, data in graph.edges(data=True):
        if data.get("relationship_type") == "BELONGS_TO":
            continue
        if data.get("confidence") in {"inferred", "unresolved"}:
            unresolved += 1
        dg.add_edge(u, v)
        if graph.nodes[u].get("module") and graph.nodes[v].get("module") and graph.nodes[u]["module"] != graph.nodes[v]["module"]:
            cross_module += 1

    per_node: dict[str, dict] = {}
    for n in dg.nodes():
        fan_in = dg.in_degree(n)
        fan_out = dg.out_degree(n)
        total = fan_in + fan_out
        instability = round(fan_out / total, 4) if total > 0 else None
        per_node[n] = {"fan_in": fan_in, "fan_out": fan_out, "instability": instability}

    sccs = compute_sccs(graph)
    cycles = detect_bounded_cycles(graph)
    is_dag, topo = compute_condensation_order(graph)

    types = [data.get("node_type") for _, data in graph.nodes(data=True)]
    return ArchitectureMetricsSummary(
        node_count=graph.number_of_nodes(),
        edge_count=dg.number_of_edges(),
        file_count=types.count("file"),
        module_count=types.count("module"),
        package_count=types.count("package"),
        endpoint_count=types.count("endpoint"),
        scc_count=len(sccs),
        cyclic_group_count=len(cycles),
        cross_module_edges=cross_module,
        layer_violation_count=layer_violation_count,
        unresolved_relationships=unresolved,
        is_dag=is_dag,
        topological_order_sample=topo[:40],
        per_node_metrics=per_node,
    )
