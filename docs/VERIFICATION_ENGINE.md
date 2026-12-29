# Sandbox Execution & Automated Fix Verification Engine (Phase 8)

Phase 8 establishes the **fail-closed sandbox execution boundary**, structured test report parsers, deterministic before-and-after comparator, verdict engine, database models, protected APIs, and `VerificationPanel` UI.

## Two Explicitly Separated Execution Modes

1. **`untrusted_repository` (Default — Fail-Closed):**
   - Requires a strong isolation backend such as **gVisor (`runsc`)** or a dedicated **microVM runner**.
   - **Never** silently falls back to ordinary Docker (`runc`).
   - Returns honest verdict `execution_unavailable` when no strong isolation runtime is present.
2. **`trusted_fixture` (Controlled Synthetic Fixtures Only):**
   - Uses `RestrictedDockerProvider` with strict flags (`--user 65534:65534`, `--network none`, `--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, `--pids-limit 128`, `--cpus 1.0`, `--memory 1024m`, `--tmpfs /tmp:rw,noexec,nosuid,size=128m`).
   - Control-plane containers (`backend`, `celery_worker`) **intentionally do NOT mount `/var/run/docker.sock`**.

## Honest Verdict Rules (`backend/app/verification/comparator.py`)

`verified_for_tested_scenarios` is returned **only** when:
1. The original target failure reproduced on baseline code.
2. The identical target test passes on patched code.
3. Required patched build checks passed.
4. Zero newly introduced regression failures occurred.
5. No security policy violation, timeout, or infrastructure outage occurred.

Other verdicts: `build_passed_only`, `fix_failed`, `regression_detected`, `original_failure_not_reproduced`, `inconclusive`, `unsupported_project`, `execution_unavailable`, `security_policy_blocked`, `cancelled`.

## Phase 8.1 Live Restricted Docker Fixture Results (`TRUSTED_FIXTURE`)

Executed inside `accessguard-sandbox:latest` (`Node.js v20.20.2`, `OpenJDK 21.0.13.1 LTS`, `Python 3.10.12`) with `--entrypoint /bin/sh --network none --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --cpus 1 --memory 512m --user 65534:65534 --tmpfs /tmp:rw,noexec,nosuid,size=128m`:

| Fixture | Runtime | Verdict | Baseline (ms) | Patched (ms) |
| --- | --- | --- | ---: | ---: |
| `java_negative_withdrawal` | `openjdk-21` | `verified_for_tested_scenarios` | 5417.7 | 4854.9 |
| `java_div_by_zero` | `openjdk-21` | `verified_for_tested_scenarios` | 4834.9 | 4892.9 |
| `java_compile_fail` | `openjdk-21` | `fix_failed` (`base=passed`, `pat=failed`) | 4753.3 | 2271.9 |
| `node_null_deref` | `node-20` | `verified_for_tested_scenarios` | 961.2 | 929.3 |
| `node_boundary` | `node-20` | `verified_for_tested_scenarios` | 929.6 | 930.4 |
| `node_regression` | `node-20` | `regression_detected` | 954.9 | 912.9 |
| `node_not_reproduced` | `node-20` | `original_failure_not_reproduced` | 910.2 | 871.9 |

All 5 security probes passed: `SEC_NON_ROOT` (`0 65534`), `SEC_READONLY_FS` (`BLOCKED`), `SEC_ENV_CLEAN` (`CLEAN_ENV`), `SEC_NET_NONE` (`NET_BLOCKED`), `SEC_TIMEOUT` (`KILLED 3027.4ms`). See [EXECUTION_SECURITY.md](EXECUTION_SECURITY.md).
