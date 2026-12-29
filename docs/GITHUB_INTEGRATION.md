# GitHub App Integration (Phase 13)

AccessGuard AI integrates with GitHub via a least-privilege **GitHub App** (disabled by default):

- `GITHUB_INTEGRATION_ENABLED=false`
- `GITHUB_REVIEW_PUBLISHING_ENABLED=false`
- `GITHUB_FIX_PR_ENABLED=false`
- `GITHUB_APP_ID`, `GITHUB_APP_SLUG`, `GITHUB_APP_PRIVATE_KEY_PATH`, `GITHUB_WEBHOOK_SECRET`

Minimum requested permissions: `metadata: read`, `contents: read` (write only for approved fix PRs), `pull_requests: read` (write only for review publishing), `checks: write`.

Live GitHub API testing requires installing a GitHub App on a disposable repository and supplying credentials in `.env` (never commit secrets).
