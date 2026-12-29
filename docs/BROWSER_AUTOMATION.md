# Browser Automation & Security Boundaries (Phase 10)

## Runtime Capability Honesty

- **Node `@playwright/test` + Chromium (`v1260`):** Installed in `frontend/` for AccessGuard's own E2E regression tests.
- **Python `playwright` (`backend/.venv`):** **Not installed** — reported honestly as `python_playwright_available: false` in `GET /api/v1/frontend-audit/capabilities`.
- **Bundled `axe-core`:** Not installed; deterministic stdlib `html.parser` WCAG 2.2 AA rules are active for approved static fixtures.
- **`untrusted_repository` mode:** **Disabled (fail-closed `execution_unavailable`)** until gVisor (`runsc`) or microVM isolation is installed and verified.

## Origin & Action Restrictions

- Only disposable origins matching `fixture://<name>` are permitted.
- Blocked: external crawling, `file://`, `javascript:`, `data:`, payment domains, AccessGuard control-plane services, shell metacharacters, and unrestricted LLM JS evaluation.
