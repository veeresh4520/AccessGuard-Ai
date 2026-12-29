# Architecture Intelligence Engine (Phase 11)

Transforms Phase 3 repository intelligence (`SourceFile`, `CodeSymbol`, `CodeRelationship`, `ApiEndpoint`) into a typed **NetworkX `MultiDiGraph`** supporting hierarchical grouping, layer classification, graph algorithms, rule evaluation, snapshot comparison, and safe diagram exports — with **zero** code execution.

## Modules (`backend/app/architecture/`)
- `schemas/architecture.py` — Typed node/edge/metric/rule/violation/cycle/SCC/impact schemas.
- `classifiers/layer_classifier.py` — Deterministic Spring Boot / React / Next.js / JS / TS layer classifier allowing `unknown` and user overrides.
- `graphs/builder.py` — Builds `MultiDiGraph` distinguishing synthetic grouping nodes (`module:*`, `package:*`) from actual source files/endpoints.
- `algorithms/graph_ops.py` — Bounded BFS, reverse change impact, Tarjan SCC, bounded representative cycle detection, condensation DAG topological sort, shortest path.
- `metrics/calculator.py` — Fan-in, fan-out, instability (`Ce/(Ca+Ce)`, `None` when denominator is 0), SCC/cycle counts, cross-module edges.
- `rules/rule_engine.py` — Declarative layer dependency rules with approved exceptions.
- `comparison/diff.py` — Snapshot-to-snapshot node/edge delta.
- `exporters/diagram_exporter.py` — Sanitized JSON & Mermaid flowchart exports.
- API: `backend/app/api/v1/architecture.py` (12 owner-checked endpoints).
- Migration: `backend/migrations/versions/0011_phase11_architecture.py` (live on Docker PostgreSQL).
