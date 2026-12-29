# Audit Dashboard & Findings Intelligence (Phase 6)

Phase 6 turns AccessGuard AI's Phase 5 multi-agent engine into a complete, real-data developer dashboard with SQL-aggregated metrics, server-side finding exploration, exact immutable snapshot source viewing, transactional triage, audit comparison, and XSS-safe downloadable reports.

## Key Capabilities

- **SQL Aggregation Engine** (`backend/app/services/audit_analytics.py`):
  - `get_audit_summary` computes `by_severity`, `by_category`, `by_agent`, `by_evidence_status`, `by_triage_status`, and `agent_status_counts` directly in PostgreSQL using `GROUP BY` — never loading all findings into Python.
  - No arbitrary security score is generated; absence of findings is explicitly framed as *not* a guarantee of security.
- **Composite Indexes** (`backend/migrations/versions/0006_phase6_triage_reports.py`):
  - `ix_findings_triage_status`
  - `ix_findings_audit_sev_cat (audit_id, severity, category)`
  - `ix_findings_audit_triage (audit_id, triage_status)`
  - `ix_findings_audit_created (audit_id, created_at)`
- **Server-Side Findings Search & Offset Pagination** (`GET /api/v1/audits/{id}/findings/search`):
  - Escapes SQL `LIKE` wildcards (`\`, `%`, `_`) with `ESCAPE '\'`.
  - Supports search (`title`, `description`, `relative_path`, `root_cause`, `fingerprint`), filters (`severity`, `category`, `agent_name`, `evidence_status`, `triage_status`, `file_path`), and stable sorting (`severity` via SQL `CASE`, `location`, `created_at`) with unique `Finding.id` tie-breaker.
  - Offset pagination is chosen for simplicity and direct page-jump UX; keyset/cursor pagination can replace it if single audits grow past tens of thousands of findings.
- **Exact Immutable Snapshot Source Viewer** (`GET /api/v1/findings/{id}/source`):
  - Loads source strictly from `finding.snapshot_id` (never a newer snapshot) with `resolve().relative_to(...)` path-traversal protection.
  - Restricts sensitive files (`restricted_sensitive`), binary files (`unsupported_binary`), and files over 1 MB (`too_large`).
- **Transactional Triage Workflow** (`POST /api/v1/findings/{id}/triage`):
  - States: `open`, `acknowledged`, `dismissed`, `accepted_risk`, `resolved`.
  - Requires a non-empty `reason` for `dismissed` and `accepted_risk`.
  - Uses **optimistic concurrency control** (`expected_version` vs. `triage_version`) returning `409 Conflict` on stale concurrent edits, and writes an immutable `finding_triage_events` row.
  - Keeps user `triage_status` strictly separate from AI `evidence_status` and `runtime_verification_status`.
- **Audit Comparison** (`GET /api/v1/audits/{base_id}/compare/{target_id}`):
  - Compares stable finding fingerprints into `newly_detected`, `recurring`, and `not_detected` (explicitly NOT confirmed fixed!).
  - Reports uncertainties when snapshots, models, or partial completion states differ.
- **Downloadable JSON & HTML Reports** (`GET /api/v1/audits/{id}/reports/{json|html}`):
  - HTML reports escape **every** interpolated value via `html.escape()` and set `X-Content-Type-Options: nosniff` + `Content-Disposition: attachment` to prevent XSS.
  - Records SHA-256 digest and size in `report_artifacts`.
- **Frontend UI** (`frontend/components/audit-dashboard-panel.tsx`):
  - Reuses existing Monaco `CodeViewer`, Monaco `DiffViewer` (explicitly labeled **Unverified**), and Recharts `BarChart` within the cream/navy/green design system.
  - Uses 300ms search debouncing and sequence guards (`searchSeqRef`, `detailSeqRef`) to prevent stale network responses from overwriting current state.
