# Frontend Audit Engine (Phase 10)

AccessGuard AI's Phase 10 engine performs framework detection, static route discovery, deterministic WCAG 2.2 AA HTML/DOM scanning, responsive overflow inspection, broken internal link checks, deduplication, and evidence-backed persistence.

## Key Modules

- **Schemas:** `backend/app/frontend_audit/schemas/frontend_audit.py`
- **Security Policy:** `backend/app/frontend_audit/policies/security_policy.py` (`FRONTEND_AUDIT_POLICY_VERSION = "1.0.0"`)
- **Framework & Route Discovery:** `backend/app/frontend_audit/discovery/framework_detector.py`, `route_discovery.py`
- **HTML/DOM A11y & Responsive Scanner:** `backend/app/frontend_audit/scanners/html_a11y_scanner.py`
- **Synthetic Fixtures (buggy + clean negative controls):** `backend/app/frontend_audit/fixtures/synthetic_frontends.py`
- **Critic & Deduplication:** `backend/app/frontend_audit/agents/critic.py`
- **LangGraph Orchestration:** `backend/app/frontend_audit/orchestration/graph.py`
- **Worker & APIs:** `backend/app/workers/frontend_audit_tasks.py`, `backend/app/api/v1/frontend_audits.py`
- **Migration:** `backend/migrations/versions/0010_phase10_frontend_audit.py` (live on Docker PostgreSQL)
- **Frontend UI:** `frontend/components/frontend-audit/FrontendAuditPanel.tsx` (`/ui-audit`)
