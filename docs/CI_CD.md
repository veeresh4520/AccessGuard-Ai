# CI/CD Pipeline (Phase 14)

Workflow: [ci.yml](file:///c:/Users/veeresh/OneDrive/Desktop/GenAi/Accessguard/.github/workflows/ci.yml)

- **Permissions:** `contents: read` (no production secrets exposed to PRs).
- **Jobs:**
  1. `backend`: Python `3.12`, `ruff check app tests`, full `pytest` suite.
  2. `frontend`: Node `20`, `npm ci`, `typecheck`, `lint`, `vitest`, `next build`.
  3. `compose-validate`: `docker compose config --quiet`.
- **CD / Deployment:** Intentionally manual — no automatic public deployment, image publishing, or paid infrastructure provisioning.
