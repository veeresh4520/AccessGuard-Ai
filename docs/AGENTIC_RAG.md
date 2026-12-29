# Agentic RAG & Routing (Phase 12)

| Query Type | Route | Primary Tools |
| --- | --- | --- |
| Change impact / "what breaks" | `impact_traversal` | `find_symbol`, `analyze_change_impact`, `search_code` |
| Architecture / cycles / SCC / layers | `architecture_service` | `get_architecture_summary`, `get_dependency_cycles` |
| Verification / sandbox verdict | `verification_lookup` | `get_verification_result` |
| UI/UX / WCAG / responsive | `frontend_audit_lookup` | `get_frontend_audit_result` |
| Patches / diffs | `findings_and_rag` | `get_patch_details`, `search_findings` |
| Bugs / security / auth | `findings_and_rag` | `search_findings`, `search_code` |
| Exact symbol lookup | `symbol_search` | `find_symbol`, `search_code` |
| General code explanation | `hybrid_rag` | `search_code`, `get_repository_overview` |

All tool calls are bounded (`max_tool_calls` 1..6) and read-only.
