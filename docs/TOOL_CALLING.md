# Read-Only Tool Calling Registry (Phase 12)

`READ_ONLY_TOOL_NAMES` allowlist in `backend/app/repository_chat/tools/registry.py`:
- `get_repository_overview`
- `search_code` (Phase 4 hybrid RAG + graph expansion)
- `find_symbol` (Phase 3)
- `get_api_endpoints` (Phase 3)
- `get_architecture_summary` (Phase 11)
- `get_dependency_cycles` (Phase 11)
- `analyze_change_impact` (Phase 11 reverse BFS)
- `search_findings` (Phase 5/6)
- `get_patch_details` (Phase 7)
- `get_verification_result` (Phase 8)
- `get_frontend_audit_result` (Phase 10)

Any tool outside this allowlist is rejected with `status="blocked"` and recorded in `tool_traces`.
