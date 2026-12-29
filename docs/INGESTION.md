# Repository Ingestion Engine — Phase 2 (`docs/INGESTION.md`)

## Architecture
```text
Browser (Next.js)
  -> POST /api/v1/projects/{id}/ingestions/{github|zip} (202 Accepted)
  -> FastAPI validates auth, ownership, concurrency limit & URL/upload size
  -> Persists IngestionJob in PostgreSQL + dispatches Celery task via Redis
  -> Celery worker atomically claims job (UPDATE ... WHERE status='queued')
  -> Creates isolated workspace keyed by job_id UUID under /data/storage/workspaces/
  -> Clones public GitHub repo (safe subprocess, shallow) OR safely extracts ZIP (no extractall())
  -> Indexes files, filters exclusions, hashes bytes (SHA-256), scans secrets, detects languages & frameworks
  -> Atomically finalizes immutable snapshot under /data/storage/snapshots/{snapshot_id}/
  -> Persists RepositorySnapshot + SourceFile rows in PostgreSQL
  -> Frontend tracks live progress (polling / SSE) & explores real files in read-only Monaco Editor
```

## Security Protections
- **GitHub SSRF & Command Injection:** HTTPS only, exact host `github.com`, port 443, no embedded creds/query/fragment, localhost/IP literals rejected, branch flag injection rejected. Subprocess uses arg array (`shell=False`), `--`, `core.hooksPath=/dev/null`, `core.symlinks=false`, `protocol.allow=never`, `protocol.https.allow=always`, `--depth 1`, `--no-recurse-submodules`, `GIT_TERMINAL_PROMPT=0`, `GIT_LFS_SKIP_SMUDGE=1`.
- **ZIP Extraction Safety:** Never calls `extractall()`. Rejects symlinks, encrypted archives, traversal (`..`), absolute/drive paths, null bytes, duplicates, excessive entry count, excessive single/total bytes, and ZIP bombs (>100:1 compression ratio). Flattens single top-level directory using a UUID temp folder.
- **Secret Handling:** Flags `.env` (except filename of `.env.example`, though `.example` files still undergo content regex scanning), private keys, and AWS/GitHub/OpenAI/Stripe key patterns across the full decoded text (up to 1 MB). `get_file_content` blocks previews of sensitive, binary, excluded, and oversized (>1 MB) files.
- **Tenant Isolation:** Every endpoint validates JWT auth and project/job/snapshot ownership (`403` for cross-user access).

## Configurable Resource Limits (`backend/app/core/config.py`)
- Max ZIP upload: `50 MB` (`MAX_ZIP_UPLOAD_BYTES`)
- Max extracted/cloned repo size: `200 MB` (`MAX_EXTRACTED_REPO_BYTES`)
- Max file count: `10,000` (`MAX_REPO_FILE_COUNT`)
- Max individual file size: `10 MB` (`MAX_INDIVIDUAL_FILE_BYTES`)
- Max text preview size: `1 MB` (`MAX_PREVIEW_FILE_BYTES`)
- Max ZIP compression ratio: `100:1` (`MAX_ZIP_COMPRESSION_RATIO`)
- Ingestion timeout: `180s` (`INGESTION_TIMEOUT_SECONDS`)
- Max concurrent ingestions per user: `2` (`MAX_CONCURRENT_INGESTIONS_PER_USER`)
- Max retries: `2` (`INGESTION_MAX_RETRIES`)

## Storage Strategy
- Shared Docker volume `storage_data` mounted at `/data/storage` on both `backend` and `celery_worker` with separated subdirectories: `uploads/`, `workspaces/`, `snapshots/`.
- Abstracted behind `SnapshotStorage` (`backend/app/ingestion/storage.py`) so local volume storage can later be swapped for S3/object storage without rewriting business logic.
