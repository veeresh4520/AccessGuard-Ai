"""Deterministic NetworkX graph algorithms (BFS, DFS, cycles, SCC, topo sort, impact, paths)."""

from __future__ import annotations

import hashlib
from collections import deque

import networkx as nx

from app.architecture.schemas.architecture import CycleGroupSchema, ImpactResultSchema, SCCGroupSchema


def _to_simple_digraph(graph: nx.MultiDiGraph, *, exclude_containment: bool = True) -> nx.DiGraph:
    dg = nx.DiGraph()
    for n, data in graph.nodes(data=True):
        dg.add_node(n, **data)
    for u, v, data in graph.edges(data=True):
        if exclude_containment and data.get("relationship_type") == "BELONGS_TO":
            continue
        if not dg.has_edge(u, v):
            dg.add_edge(u, v, relationship_types=[data.get("relationship_type", "DEPENDS_ON")])
        else:
            rt = data.get("relationship_type", "DEPENDS_ON")
            if rt not in dg[u][v]["relationship_types"]:
                dg[u][v]["relationship_types"].append(rt)
    return dg


def bounded_bfs(
    graph: nx.MultiDiGraph,
    start_node: str,
    *,
    reverse: bool = False,
    max_depth: int = 3,
    max_nodes: int = 100,
) -> dict[str, int]:
    """Bounded BFS returning {node_id: distance} excluding start_node. O(V+E)."""
    dg = _to_simple_digraph(graph, exclude_containment=True)
    if start_node not in dg:
        return {}
    view = dg.reverse(copy=False) if reverse else dg
    visited: dict[str, int] = {start_node: 0}
    queue: deque[str] = deque([start_node])
    while queue and len(visited) <= max_nodes:
        cur = queue.popleft()
        d = visited[cur]
        if d >= max_depth:
            continue
        for nxt in view.neighbors(cur):
            if nxt not in visited:
                if len(visited) > max_nodes:
                    break
                visited[nxt] = d + 1
                queue.append(nxt)
    visited.pop(start_node, None)
    return visited


def compute_change_impact(
    graph: nx.MultiDiGraph,
    target_node_id: str,
    *,
    max_depth: int = 3,
) -> ImpactResultSchema:
    rev = bounded_bfs(graph, target_node_id, reverse=True, max_depth=max_depth)
    fwd = bounded_bfs(graph, target_node_id, reverse=False, max_depth=1)
    direct_dep = sorted(n for n, d in rev.items() if d == 1)
    indirect_dep = sorted(n for n, d in rev.items() if d > 1)
    return ImpactResultSchema(
        target_node_id=target_node_id,
        max_depth=max_depth,
        direct_dependents=direct_dep,
        indirect_dependents=indirect_dep,
        direct_dependencies=sorted(fwd.keys()),
    )


def compute_sccs(graph: nx.MultiDiGraph) -> list[SCCGroupSchema]:
    """Tarjan-based SCC detection via NetworkX; flags self-loops and multi-node cycles."""
    dg = _to_simple_digraph(graph, exclude_containment=True)
    groups: list[SCCGroupSchema] = []
    for comp in nx.strongly_connected_components(dg):
        members = sorted(comp)
        has_self = any(dg.has_edge(m, m) for m in members)
        if len(members) > 1 or has_self:
            cid = hashlib.sha256(",".join(members).encode("utf-8")).hexdigest()[:12]
            groups.append(SCCGroupSchema(scc_id=f"scc-{cid}", members=members, size=len(members), has_self_loop=has_self))
    return sorted(groups, key=lambda s: (-s.size, s.scc_id))


def detect_bounded_cycles(graph: nx.MultiDiGraph, *, max_cycles: int = 25) -> list[CycleGroupSchema]:
    """Bounded cycle detection using SCCs + representative shortest cycle per SCC (avoids exponential blowup)."""
    dg = _to_simple_digraph(graph, exclude_containment=True)
    cycles: list[CycleGroupSchema] = []
    for comp in nx.strongly_connected_components(dg):
        if len(cycles) >= max_cycles:
            break
        members = sorted(comp)
        if len(members) == 1:
            m = members[0]
            if dg.has_edge(m, m):
                cycles.append(
                    CycleGroupSchema(
                        cycle_id=f"cyc-{hashlib.sha256(m.encode()).hexdigest()[:10]}",
                        members=[m],
                        path=[m, m],
                        relationship_types=list(dg[m][m]["relationship_types"]),
                    )
                )
            continue
        sub = dg.subgraph(members)
        for path in nx.simple_cycles(sub):
            rel_types: list[str] = []
            for i in range(len(path)):
                u = path[i]
                v = path[(i + 1) % len(path)]
                rel_types.extend(sub[u][v]["relationship_types"])
            cid = hashlib.sha256("->".join(path).encode("utf-8")).hexdigest()[:10]
            cycles.append(
                CycleGroupSchema(
                    cycle_id=f"cyc-{cid}",
                    members=sorted(path),
                    path=path + [path[0]],
                    relationship_types=sorted(set(rel_types)),
                )
            )
            break  # One representative cycle per SCC prevents combinatorial explosion
    return cycles


def compute_condensation_order(graph: nx.MultiDiGraph) -> tuple[bool, list[str]]:
    """Return (is_dag, topological_order_of_condensation_or_graph)."""
    dg = _to_simple_digraph(graph, exclude_containment=True)
    if nx.is_directed_acyclic_graph(dg):
        return True, list(nx.topological_sort(dg))
    cond = nx.condensation(dg)
    order: list[str] = []
    for cid in nx.topological_sort(cond):
        members = sorted(cond.nodes[cid]["members"])
        order.append(members[0] if len(members) == 1 else f"SCC[{len(members)}]")
    return False, order


def bounded_shortest_path(graph: nx.MultiDiGraph, source: str, target: str) -> list[str]:
    dg = _to_simple_digraph(graph, exclude_containment=True)
    if source not in dg or target not in dg:
        return []
    try:
        return list(nx.shortest_path(dg, source, target))
    except nx.NetworkXNoPath:
        return []
