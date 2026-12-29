# Graph Algorithms Reference (Phase 11)

All dependency algorithms in `backend/app/architecture/algorithms/graph_ops.py` run on a dependency-only projection **excluding `BELONGS_TO` containment edges**:

| Algorithm | Function | Complexity | Purpose |
| --- | --- | --- | --- |
| Bounded BFS | `bounded_bfs` | `O(V + E)` | Forward/reverse dependency traversal with depth & node caps |
| Change Impact | `compute_change_impact` | `O(V + E)` | Reverse BFS separating direct (`d=1`) vs indirect (`d>1`) dependents |
| Tarjan SCC | `compute_sccs` | `O(V + E)` | Finds strongly connected groups & self-loops |
| Bounded Cycles | `detect_bounded_cycles` | Bounded per SCC | Reports 1 representative cycle per SCC (prevents exponential blowup) |
| Condensation Order | `compute_condensation_order` | `O(V + E)` | Topological order for DAGs, or condensation DAG order when cyclic |
| Shortest Path | `bounded_shortest_path` | `O(V + E)` | Shortest directed dependency chain between two nodes |
