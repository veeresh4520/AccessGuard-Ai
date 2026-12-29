# Agent Tools Reference (Phase 5)

All agent tools are implemented in `backend/app/agents/tools.py` inside `AgentToolkit`. They are **read-only, snapshot-isolated, and bounded** — agents have zero shell, write, or arbitrary network access.

| Tool | Purpose | Safety Guard |
| :--- | :--- | :--- |
| `list_repository_files` | Lists non-excluded snapshot files | Snapshot-scoped, capped limit |
| `get_repository_overview` | Summarizes file count, endpoints, symbols, scanner hits | Read-only metadata |
| `get_file_content` | Reads source file text | `resolve().relative_to(snapshot_root)`, char-capped |
| `get_source_range` | Reads numbered line slice directly from disk | `resolve().relative_to(snapshot_root)`, works past char truncation |
| `find_symbol` | Finds Tree-sitter symbols by name | Escaped `ILIKE ... ESCAPE '\'` |
| `get_related_files` | Bounded BFS over Phase 3 NetworkX graph | Depth & node caps |
| `list_api_endpoints` | Lists extracted API routes | Snapshot-scoped, capped |
| `semantic_search` | Phase 4 `pgvector` cosine search | Model/version/dim + `min_similarity` filter |
| `keyword_search` | Phase 4 Postgres FTS + escaped `LIKE` | SQL-injection safe |
| `retrieve_context` | Hybrid RRF + graph expansion within token budget | Deduplicated, token-budgeted |
| `get_scanner_findings` | Returns normalized deterministic scanner hits | Secret values redacted |

Every invocation is logged to `agent_tool_calls` with `tool_name`, `input_summary`, `result_count`, `truncated`, `duration_ms`, and `status`.
