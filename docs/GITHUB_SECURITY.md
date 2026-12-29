# GitHub Security Controls (Phase 13)

- Constant-time HMAC-SHA256 verification on exact raw request body (`verify_webhook_signature`).
- Safe fail-closed defaults (`GITHUB_INTEGRATION_ENABLED`, `GITHUB_REVIEW_PUBLISHING_ENABLED`, `GITHUB_FIX_PR_ENABLED` all `false`).
- Explicit dual approval flags (`approved_by_user=true` AND `confirm_create_pr=true`) required for fix PR requests — never auto-merges or force-pushes.
- Private keys and installation tokens are never sent to the frontend, logged, or stored in API responses.
- Cross-user and cross-project ownership verified on every connection, PR, review, and fix-PR endpoint.
