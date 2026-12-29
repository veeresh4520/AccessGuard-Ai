# Security Hardening Summary (Phase 14)

- **Config Validation (`config.py`):** Fails closed if `APP_ENV=production` uses default secrets, weak JWT keys (`<32` chars), `AUTH_COOKIE_SECURE=false`, wildcard CORS (`*`), or default DB passwords.
- **Network Boundaries:** PostgreSQL and Redis publish no host ports; `/metrics` is denied externally by Nginx; `accessguard-backend` does not mount `/var/run/docker.sock`.
- **Sandbox Isolation:** `UNTRUSTED_REPOSITORY` remains fail-closed (`execution_unavailable`) until gVisor (`runsc`) or microVM isolation is installed.
- **GitHub Safety:** All write flags default to `false`; webhooks verify raw-body HMAC-SHA256 in constant time with streaming size limits and installation-scoped matching.
- **CI Permissions:** `.github/workflows/ci.yml` uses least-privilege `permissions: contents: read`.
