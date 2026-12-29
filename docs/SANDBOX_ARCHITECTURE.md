# Sandbox Architecture & Security Boundaries (Phase 8)

## Control Plane vs. Execution Plane Separation

- **Control plane** (`FastAPI`, `PostgreSQL`, `Redis`, `Celery`): owns user authentication, ownership validation, database state, LLM planning, and result persistence. **Zero Docker socket access.**
- **Execution plane** (`SandboxProvider` abstraction): isolates untrusted code execution behind explicit policy validation (`SandboxSecurityPolicy`).
  - `UnavailableIsolatedProvider`: honest fail-closed default for `untrusted_repository`.
  - `RestrictedDockerProvider`: hardened Docker runner reserved strictly for `trusted_fixture`.

## Enforced Controls (Policy `1.0.0`)

- Non-root (`65534:65534`), no `--privileged`, `--cap-drop ALL`, `no-new-privileges`, `--read-only` root filesystem, `--network none`, `--pids-limit 128`, `--cpus 1.0`, `--memory 1024m`, noexec/nosuid `/tmp` tmpfs.
- ANSI escape stripping + 1 MB log cap (`sanitize_logs`).
- XXE protection in JUnit XML parser (rejects `<!DOCTYPE` and `<!ENTITY`).
- Explicit `authorized: true` execution gate on `POST /api/v1/patches/{patch_id}/verifications`.

## Residual Risks & Prerequisites for Untrusted Execution

Ordinary Docker (`runc`) shares the host Linux kernel and is **not** sufficient isolation against arbitrary hostile repositories. Before enabling `untrusted_repository` mode in production, deploy a dedicated runner service backed by **gVisor (`runsc`)** or **Firecracker/Kata microVMs** with separate egress policies and credential-free volumes.

## Phase 8.1 Host Verification

- Local `accessguard-sandbox:latest` (`1.83GB`) contains `Node.js v20.20.2`, `OpenJDK 21.0.13.1 LTS`, and `Python 3.10.12`.
- Installed Docker runtimes: `runc`, `io.containerd.runc.v2`, `nvidia` (**no gVisor/microVM**).
- `/var/run/docker.sock` inside `accessguard-backend`: **`NOT_MOUNTED`**.
- See [EXECUTION_SECURITY.md](EXECUTION_SECURITY.md) for the full 5/5 security probe results.
