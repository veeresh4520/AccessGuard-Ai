# Audit Evaluation Notes (Phase 5)

Phase 5 separates **mocked unit verification**, **deterministic scanner verification**, and **live LLM evaluation** so results are never overstated.

## Controlled Test Cases Verified

| Fixture / Check | Expected Behavior | Result |
| :--- | :--- | :--- |
| Hardcoded secret literal (`app.ts`) | Flagged as `secret_hardcoded_credential`; raw value redacted (`[REDACTED]`) | Passed (unit + live Docker) |
| SQL string concatenation (`UserRepo.ts`) | Flagged as `sql_string_concat` (`high`) | Passed (unit + live Docker) |
| Empty swallowed `catch (e) {}` | Flagged as `empty_catch_block` (`low`) | Passed (unit + live Docker) |
| Balance subtraction (`BankAccount.java`) | Flagged as `negative_balance_check_missing` (`medium`) | Passed (unit + live Docker) |
| Fabricated file path (`src/DoesNotExist.java`) | Dropped by deterministic `evidence_validator` | Passed (unit test) |
| Hallucinated / low-value style finding | Rejected by Critic Agent (`decision="reject"`) | Passed (mocked LLM test) |
| Same line, different categories (`injection` vs `n_plus_one`) | Preserved as 2 distinct findings | Passed (unit test) |
| Cross-user access | `403 Forbidden` on all audit/finding endpoints | Passed (live Docker) |

## Honest Limitations

- Full multi-model comparative precision/recall/F1 benchmarking across Gemini, Groq, and local Ollama (`qwen2.5:3b`) requires running the labeled corpus against live configured providers. Because `LLM_PROVIDER=disabled` by default (privacy-first, no cloud API keys configured), live cloud LLM comparison metrics are **not claimed**.
- Optional CLI scanners (`semgrep`, `gitleaks`, `osv-scanner`) are not installed inside the current container image; they cleanly report `status: "unavailable"`.
