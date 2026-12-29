"""Sandbox provider abstraction, fail-closed untrusted provider, and restricted Docker provider."""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.verification.policies import ExecutionMode, ResourceLimits, SandboxSecurityPolicy

_ANSI_RE = re.compile(r"\x1b(?:\][^\x07]*(?:\x07|\x1b\\)|\[[0-9;]*[A-Za-z]|.)")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_logs(raw: str, max_bytes: int = 1_048_576) -> str:
    """Strip terminal ANSI/OSC escape sequences, control characters, and cap log size."""
    cleaned = _CTRL_RE.sub("", _ANSI_RE.sub("", raw or ""))
    encoded = cleaned.encode("utf-8", errors="ignore")
    if len(encoded) > max_bytes:
        return encoded[:max_bytes].decode("utf-8", errors="ignore") + "\n...[LOG TRUNCATED]"
    return cleaned


@dataclass
class SandboxExecutionResult:
    provider: str
    status: str  # completed | failed | timed_out | unavailable | policy_blocked
    exit_code: int | None
    timed_out: bool
    duration_ms: float
    logs: str
    runtime_image: str = ""
    resource_limits: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class SandboxProvider(ABC):
    name: str
    supports_untrusted: bool = False

    @abstractmethod
    def capabilities(self) -> dict[str, Any]:
        ...

    @abstractmethod
    def execute(
        self,
        *,
        workspace: Path,
        command: list[str],
        runtime_image: str,
        mode: ExecutionMode,
        policy: SandboxSecurityPolicy,
        limits: ResourceLimits,
    ) -> SandboxExecutionResult:
        ...


class UnavailableIsolatedProvider(SandboxProvider):
    """Honest fail-closed provider for UNTRUSTED_REPOSITORY mode when gVisor/microVM is absent."""

    name = "isolated_unavailable"
    supports_untrusted = False

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "available": False,
            "supports_untrusted": False,
            "isolation_backend": None,
            "reason": "No gVisor (runsc) or dedicated microVM runtime detected. Ordinary Docker fallback is forbidden.",
        }

    def execute(
        self,
        *,
        workspace: Path,
        command: list[str],
        runtime_image: str,
        mode: ExecutionMode,
        policy: SandboxSecurityPolicy,
        limits: ResourceLimits,
    ) -> SandboxExecutionResult:
        _ = (workspace, command, mode, policy)
        return SandboxExecutionResult(
            provider=self.name,
            status="unavailable",
            exit_code=None,
            timed_out=False,
            duration_ms=0.0,
            logs="",
            runtime_image=runtime_image,
            resource_limits=limits.to_dict(),
            error="Strong isolation backend (gVisor/microVM) is not configured for untrusted repositories.",
        )


class RestrictedDockerProvider(SandboxProvider):
    """Hardened Docker runner strictly for TRUSTED_FIXTURE mode only."""

    name = "restricted_docker"
    supports_untrusted = False

    def capabilities(self) -> dict[str, Any]:
        docker_bin = shutil.which("docker")
        return {
            "provider": self.name,
            "available": bool(docker_bin),
            "supports_untrusted": False,
            "isolation_backend": "docker_runc_restricted" if docker_bin else None,
            "reason": None if docker_bin else "Docker CLI not available in control-plane container (by design; no docker.sock mounted).",
        }

    def execute(
        self,
        *,
        workspace: Path,
        command: list[str],
        runtime_image: str,
        mode: ExecutionMode,
        policy: SandboxSecurityPolicy,
        limits: ResourceLimits,
    ) -> SandboxExecutionResult:
        ok, reason = policy.validate_for_mode(mode, has_strong_isolation=False)
        if not ok:
            return SandboxExecutionResult(
                provider=self.name,
                status="policy_blocked",
                exit_code=None,
                timed_out=False,
                duration_ms=0.0,
                logs="",
                runtime_image=runtime_image,
                resource_limits=limits.to_dict(),
                error=reason,
            )

        docker_bin = shutil.which("docker")
        if not docker_bin:
            return SandboxExecutionResult(
                provider=self.name,
                status="unavailable",
                exit_code=None,
                timed_out=False,
                duration_ms=0.0,
                logs="",
                runtime_image=runtime_image,
                resource_limits=limits.to_dict(),
                error="Docker daemon socket is intentionally not mounted in the control-plane container.",
            )

        cmd = [
            docker_bin, "run", "--rm",
            *policy.docker_flags(limits),
            "-v", f"{workspace.resolve()}:/workspace:rw",
            "-w", "/workspace",
            runtime_image,
            *command,
        ]
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=limits.command_timeout_seconds,
                shell=False,
                check=False,
            )
            dt = round((time.perf_counter() - t0) * 1000, 2)
            logs = sanitize_logs((proc.stdout or "") + "\n" + (proc.stderr or ""), limits.max_log_bytes)
            return SandboxExecutionResult(
                provider=self.name,
                status="completed" if proc.returncode == 0 else "failed",
                exit_code=proc.returncode,
                timed_out=False,
                duration_ms=dt,
                logs=logs,
                runtime_image=runtime_image,
                resource_limits=limits.to_dict(),
            )
        except subprocess.TimeoutExpired:
            return SandboxExecutionResult(
                provider=self.name,
                status="timed_out",
                exit_code=None,
                timed_out=True,
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                logs="",
                runtime_image=runtime_image,
                resource_limits=limits.to_dict(),
                error=f"Execution timed out after {limits.command_timeout_seconds}s.",
            )
        except OSError as exc:
            return SandboxExecutionResult(
                provider=self.name,
                status="unavailable",
                exit_code=None,
                timed_out=False,
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                logs="",
                runtime_image=runtime_image,
                resource_limits=limits.to_dict(),
                error=f"Sandbox invocation error: {type(exc).__name__}",
            )


def get_sandbox_provider(mode: ExecutionMode) -> SandboxProvider:
    if mode == "untrusted_repository":
        return UnavailableIsolatedProvider()
    return RestrictedDockerProvider()


def get_sandbox_capabilities() -> dict[str, Any]:
    untrusted = UnavailableIsolatedProvider().capabilities()
    trusted = RestrictedDockerProvider().capabilities()
    return {
        "security_policy_version": SandboxSecurityPolicy().policy_version,
        "default_mode": "untrusted_repository",
        "modes": {
            "untrusted_repository": untrusted,
            "trusted_fixture": trusted,
        },
        "default_limits": ResourceLimits().to_dict(),
    }
