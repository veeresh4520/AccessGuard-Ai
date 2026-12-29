# Database Schema (Phase 0)

Engine: **PostgreSQL 16** (via `pgvector/pgvector:pg16` Docker image). Managed by **SQLAlchemy 2.0** and **Alembic** (`backend/migrations/versions/0001_initial_users_projects.py`).

## Tables

### `users`
| Column | Type | Constraints | Purpose |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | Unique user identifier |
| `email` | `VARCHAR(255)` | NOT NULL, UNIQUE, INDEX (`ix_users_email`) | Login identifier (stored lowercase) |
| `username` | `VARCHAR(50)` | NOT NULL, UNIQUE, INDEX (`ix_users_username`) | Display handle |
| `password_hash` | `VARCHAR(255)` | NOT NULL | Argon2id password hash (never plaintext) |
| `is_active` | `BOOLEAN` | NOT NULL, default `true` | Allows disabling accounts |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC creation time |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC last update time |

### `projects`
| Column | Type | Constraints | Purpose |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | PK | Unique project identifier |
| `user_id` | `UUID` | NOT NULL, FK -> `users.id` (`ON DELETE CASCADE`), INDEX (`ix_projects_user_id`) | Project owner for tenant isolation |
| `name` | `VARCHAR(120)` | NOT NULL | Project display name |
| `description` | `TEXT` | NULL | Optional project description |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | UTC creation time |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | UTC last update time |

- Unique constraint: `uq_projects_user_id_name (user_id, name)` — prevents duplicate project names for the same user while allowing two different users to use the same project name.
- Relationship: One `User` has many `Project` rows (`cascade="all, delete-orphan"`).

## Phase 4 Tables — RAG & `pgvector` (`0004_rag_pgvector`)

Enables `CREATE EXTENSION IF NOT EXISTS vector` on PostgreSQL (`pgvector/pgvector:pg16`, extension `0.8.7`).

### `knowledge_index_versions`
Records each completed index build for `(snapshot_id, embedding_model, chunking_config_version)` with provider, version, dimension, chunk counts, reuse stats, and status.

### `knowledge_indexing_jobs`
Authoritative background job state (`queued`, `running`, `cancellation_requested`, `completed`, `partial`, `failed`, `cancelled`), stage, progress counters, `retry_count`, `max_retries`, `celery_task_id`, and sanitized `error_code`/`error_message`.

### `code_chunks`
Structure-aware source chunks scoped to `(project_id, snapshot_id, source_file_id)`. Preserves `relative_path`, `language`, optional `symbol_id`, `qualified_symbol_name`, `chunk_type`, 1-based `start_line`/`end_line`, original `content`, `content_hash`, `embedding_input_hash`, `token_count`, and `search_text`. Indexed with a PostgreSQL GIN full-text index (`ix_code_chunks_fts` using `to_tsvector('simple', ...)`).

### `chunk_embeddings`
Stores dense vector embeddings (`EmbeddingVector` → `pgvector` `VECTOR` on PostgreSQL, `JSON` on SQLite unit tests) along with `embedding_provider`, `embedding_model`, `embedding_model_version`, `embedding_dimension`, and `embedding_input_hash`. Unique on `(chunk_id, embedding_model, embedding_dimension)`. Reused **only** within the same `project_id` when model, version, dimension, and `embedding_input_hash` all match.

## Phase 5 Tables — Multi-Agent Audits (`0005_multi_agent_audits`)

Created by `backend/migrations/versions/0005_multi_agent_audits.py`:
- `audits`, `audit_tasks`, `agent_runs`, `agent_tool_calls`, `scanner_runs`
- `candidate_findings`, `findings`, `finding_evidence`, `finding_reviews`
- `llm_usage_records`, `audit_checkpoints`

No API keys or raw secret values are stored in any column. On retry (`retry_count > 0`), prior child rows (including `finding_evidence` via `finding_id` subquery) are cleanly removed before persisting the new run.

## Phase 6 Schema Additions (`0006_phase6_triage_reports`)

- Added `triage_status` (default `'open'`, indexed) and `triage_version` (default `1`, optimistic concurrency lock) to `findings`.
- Added composite indexes: `ix_findings_audit_sev_cat`, `ix_findings_audit_triage`, `ix_findings_audit_created`.
- Added `finding_triage_events` (immutable audit trail of triage transitions).
- Added `report_artifacts` (SHA-256 hash, format, size, and owner metadata for generated JSON/HTML reports).

## Phase 7 Schema Additions (`0007_phase7_patch_engine`)

- `patch_generation_jobs` — Authoritative async job state, stage, revisions, provider/model, tokens, retries.
- `patches` — Versioned patches (`UNIQUE(finding_id, version_number)`), parent link, separate `validation_status`, `review_status`, and `runtime_verification_status` (`not_executed`).
- `patch_edits` — Structured line-range edits with expected SHA-256 hash and original text.
- `patch_changed_files` — Original/candidate hashes, line counts, and Tree-sitter syntax regression status.
- `patch_reviews` — Critic agent and human review audit trail.

## Phase 8 Schema Additions (`0008_phase8_verification`)

- `verification_jobs` — Authoritative job status, separate `verdict`, `execution_mode`, `security_policy_version`, source/patch/test hashes, build statuses, and sanitized logs.
- `sandbox_executions` — Per-target (`original` / `patched`) container execution metadata, exit code, timeout, and enforced resource limits.
- `verification_test_results` — Normalized JUnit/Jest/Vitest test cases (`passed | failed | skipped | error`).
- `verification_artifacts` — SHA-256 hash, type, size, and metadata of verification artifacts.
