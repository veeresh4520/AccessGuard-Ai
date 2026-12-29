# Multi-Agent AI & Error Detection Engine (Phase 5)

AccessGuard AI's Phase 5 engine orchestrates deterministic static scanners, Phase 3 Tree-sitter/NetworkX repository intelligence, Phase 4 hybrid RAG retrieval, and optional LLM specialist agents using **LangGraph**.

## LangGraph Workflow

```text
START
  -> collect_overview (full non-excluded snapshot file set + summary)
  -> run_scanners (builtin redacted scanner + optional Semgrep/Gitleaks/OSV-Scanner)
  -> supervisor_plan (deterministic bounded task assignment)
  -> specialist_analysis (bug_detection, security, edge_case, performance)
  -> validate_and_deduplicate (file/line/excerpt check + SHA-256 fingerprint)
  -> critic_review (independent review + secret-flagged file cloud guard)
  -> END
```

Every node records a lightweight checkpoint row in `audit_checkpoints` using conditional SQL updates so concurrent `POST /audits/{id}/cancel` requests are never overwritten.

## Agents & Responsibilities

| Agent | Prompt | Focus |
| :--- | :--- | :--- |
| `supervisor` | `prompts/supervisor/v1.md` | Deterministic bounded planning across eligible files and scanner evidence |
| `bug_detection` | `prompts/bug_detection/v1.md` | Logic bugs, null dereferences, division by zero, swallowed exceptions, business logic |
| `security` | `prompts/security/v1.md` | Auth/authz, injection, hardcoded secrets (redacted), input validation, scanner correlation |
| `edge_case` | `prompts/edge_case/v1.md` | Negative/zero/empty boundaries, duplicates, concurrency, timeouts |
| `performance` | `prompts/performance/v1.md` | N+1 queries, nested loops, missing pagination, resource leaks |
| `critic` | `prompts/critic/v1.md` | Independently validates or rejects candidate findings against source evidence |

## Deterministic Evidence Validation

Before any candidate becomes a `Finding`, `backend/app/agents/evidence_validator.py` verifies:
1. File exists in the authorized snapshot's non-excluded file set.
2. Line range is valid (`1 <= start_line <= end_line <= file_length`).
3. Cited excerpt overlaps actual source bytes on disk (unless `[REDACTED]`).
4. Duplicates are merged by normalized `(path, overlapping lines, category)` so unrelated issues on the same line are preserved.

## Limitations

- Static analysis only — **no** uploaded repository code is executed, and `runtime_verification_status` remains `pending`.
- Absence of findings does not guarantee a repository is bug-free or secure.
- Optional CLI scanners (`semgrep`, `gitleaks`, `osv-scanner`) report `unavailable` honestly if not installed in the container.
