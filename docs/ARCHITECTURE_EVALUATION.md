# Architecture Evaluation & Benchmarks (Phase 11)

Verified by `backend/tests/test_phase11_architecture.py`:

- **DAG / Diamond / Shortest Path / Reverse Impact:** Verified exact outputs and unreachable empty path (`D -> A == []`).
- **Cycles / Multiple SCCs / Self-Loop / Condensation:** Detected both `{A, B}` mutual cycle and `{C}` self-loop; condensation topological ordering verified acyclic.
- **Layer Classification & Rules:** Verified `api`, `persistence`, `testing`, `unknown`, `layer-api-no-persistence` violation, and `instability` (`1.0` for `ctrl`, `0.0` for `model`).
- **Mermaid Security:** Stripped `<script>`, quotes, brackets, and newlines from node labels before emitting `flowchart LR`.
- **Snapshot Comparison:** Verified exact `added_nodes`, `node_count_delta`, `edge_count_delta`.
- **Large Graph Benchmark:** 500-node / 499-edge dependency chain computed full metrics, SCCs, cycles, and topological ordering in `< 2000ms` (budget enforced in test).
- **API Ownership:** Cross-user access to analysis, graph, and Mermaid export returns `403 Forbidden`.
