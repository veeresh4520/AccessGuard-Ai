# Change Impact Analysis (Phase 11)

`GET /api/v1/architecture/{analysis_id}/impact?node_id=<id>&max_depth=3` runs a reverse BFS over the dependency-only projection (`BELONGS_TO` excluded):

- **`direct_dependents`** (`distance == 1`): immediate callers/importers of the target.
- **`indirect_dependents`** (`distance > 1`): transitive upstream dependents up to `max_depth` (capped at `5`).
- **`direct_dependencies`**: immediate forward dependencies of the target.

**Limitation:** Static reverse-graph traversal identifies *potential* impact only — it does not prove every reachable component will fail after modification.
