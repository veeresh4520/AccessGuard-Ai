# Deployment Guide (Phase 14)

1. Copy `.env.example` to `.env` and populate strong random values (`JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, `APP_ENV=production`, `AUTH_COOKIE_SECURE=true`, explicit `CORS_ALLOWED_ORIGINS`).
2. Validate config: `docker compose -f docker-compose.yml -f docker-compose.prod.yml config --quiet`.
3. Terminate TLS at Nginx or an upstream load balancer before exposing publicly.
4. Keep `GITHUB_INTEGRATION_ENABLED=false`, `GITHUB_FIX_PR_ENABLED=false`, and `UNTRUSTED_REPOSITORY` execution disabled until their respective prerequisites are configured and independently verified.
5. Never deploy, push images, or purchase paid infrastructure without explicit approval.
