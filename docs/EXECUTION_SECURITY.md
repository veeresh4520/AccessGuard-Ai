# Execution Security Policy — AccessGuard AI

This document defines the enforced security controls, trust boundaries, and verified sandbox probe results for Phase 8 / Phase 8.1 automated fix verification.

## 1. Execution Mode Separation

| Mode | Status | Backend | Purpose |
| --- | --- | --- | --- |
| `TRUSTED_FIXTURE` | Enabled (local Docker Desktop) | `RestrictedDockerProvider` | Explicitly approved synthetic repositories reviewed by the developer |
| `UNTRUSTED_REPOSITORY` | **Disabled (fail-closed)** | Requires gVisor (`runsc`) or dedicated microVM | Arbitrary user-uploaded GitHub/ZIP repositories |

- `UNTRUSTED_REPOSITORY` returns `execution_unavailable` and **never** silently downgrades to ordinary Docker (`runc`).
- On the local Docker Desktop host inspected in Phase 8.1, installed runtimes are `runc`, `io.containerd.runc.v2`, and `nvidia` (no gVisor or microVM runtime).

## 2. Control Plane Isolation

- The FastAPI backend (`accessguard-backend`), PostgreSQL (`accessguard-postgres`), Redis (`accessguard-redis`), and Celery worker (`accessguard-celery-worker`) do **not** mount `/var/run/docker.sock`.
- Verified directly inside `accessguard-backend`: `/var/run/docker.sock` → **`NOT_MOUNTED`**.
- Sandbox containers receive zero application API keys, zero database credentials, zero Redis credentials, and zero Docker socket access.

## 3. Enforced Container Controls (`TRUSTED_FIXTURE`)

All trusted fixture runs execute with:

- `--entrypoint /bin/sh` (prevents default image entrypoint from writing outside tmpfs)
- `--network none`
- `--read-only` root filesystem
- `--cap-drop ALL`
- `--security-opt no-new-privileges`
- `--pids-limit 128`
- `--cpus 1`
- `--memory 512m`
- `--user 65534:65534` (non-root `nobody:nogroup`)
- `--tmpfs /tmp:rw,noexec,nosuid,size=128m`

## 4. Verified Phase 8.1 Security Probes

Executed against `accessguard-sandbox:latest` (`Node.js v20.20.2`, `OpenJDK 21.0.13.1 LTS`, `Python 3.10.12`):

| Probe | Expected | Actual Result | Status |
| --- | --- | --- | --- |
| Non-root UID | `uid=65534` | `0 65534` | PASS |
| Read-only root FS | Write blocked | `BLOCKED` | PASS |
| Host/app secret isolation | No app secrets in env | `CLEAN_ENV` | PASS |
| Network isolation | Outbound blocked | `NET_BLOCKED` | PASS |
| Execution deadline | Timeout killed | `KILLED 3027.4ms` | PASS |

## 5. Residual Risks & Limitations

- Ordinary Docker containers (`runc`) share the Linux host kernel and are **not** sufficient isolation against hostile arbitrary repositories.
- Production untrusted execution requires a dedicated isolated runner service backed by gVisor (`runsc`) or Firecracker/Kata microVMs, separate from the application control plane.
