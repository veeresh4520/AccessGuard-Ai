# AI-Powered Patch Generation Engine (Phase 7)

AccessGuard AI's Phase 7 engine produces **minimal, versioned, deterministically validated, reviewable patches** for audit findings. It **never** modifies immutable snapshots, executes uploaded repository code, applies patches automatically, or marks findings resolved.

## LangGraph Workflow (`backend/app/patches/workflow.py`)

```text
START
  -> retrieve_context   (exact snapshot file + SHA-256 + Phase 4 hybrid RAG context)
  -> analyze_impact     (bounded BFS over Phase 3 NetworkX graph)
  -> plan_repair        (Patch Planning Agent -> RepairPlan JSON)
  -> generate_edits     (Patch Generation Agent -> StructuredEdit[])
  -> validate_and_diff  (deterministic validator + difflib unified diff + git apply --check + Tree-sitter syntax check)
  -> critic_review      (Patch Critic Agent -> accepted | revision_required | rejected | insufficient_context)
  -> END (bounded conditional revision loops capped by max_revisions)
```

## Deterministic Validation (`backend/app/patches/validator.py`)

Before any diff is accepted, plain Python verifies:
- Safe relative path (blocks absolute paths, `..`, Windows drive letters, symlinks, workspace escapes; preserves dotfiles like `.env`).
- Blocks sensitive, binary, and non-UTF-8 files.
- Exact SHA-256 `expected_file_hash` match against original snapshot bytes.
- Exact 1-based inclusive `[start_line, end_line]` original text match (CRLF/LF and missing trailing newline preserved).
- No overlapping or duplicate edits.
- Edits apply to **in-memory copies only** — original snapshot files remain untouched.

## Lifecycle Separation

- **Job status:** `queued | running | completed | failed | cancelled`
- **Patch validation status:** `draft | validation_failed | static_checks_passed | critic_rejected | ready_for_review | insufficient_context`
- **User review status:** `pending | approved | rejected`
- **Runtime verification status:** `not_executed` (reserved for Phase 8 sandbox execution)

## Security & Limitations

- Versioned prompts (`patch_planner/v1.md`, `patch_generator/v1.md`, `patch_critic/v1.md`) wrap source code in `<untrusted_source>` delimiters.
- `git apply --check` runs inside an isolated `TemporaryDirectory` with `shell=False` and strict timeout.
- Tree-sitter syntax comparison checks for regressions in parse diagnostics — it does **not** prove compilation or runtime correctness.
- User approval updates review metadata only; applying patches to a real repository requires explicit human action (or future authorized workflows).
