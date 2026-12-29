"""Sandbox security policy, resource limits, and trusted runtime environment registry."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

ExecutionMode = Literal["trusted_fixture", "untrusted_repository"]
SECURITY_POLICY_VERSION = "1.0.0"


@dataclass(frozen=True)
class ResourceLimits:
    cpus: float = 1.0
    memory_mb: int = 1024
    pids_limit: int = 128
    workspace_mb: int = 500
    command_timeout_seconds: int = 120
    total_deadline_seconds: int = 600
    max_log_bytes: int = 1_048_576
    max_concurrent_per_user: int = 1

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class SandboxSecurityPolicy:
    policy_version: str = SECURITY_POLICY_VERSION
    non_root: bool = True
    privileged: bool = False
    drop_all_caps: bool = True
    no_new_privileges: bool = True
    read_only_root: bool = True
    network_disabled: bool = True
    mount_docker_socket: bool = False
    pass_host_secrets: bool = False
    require_strong_isolation_for_untrusted: bool = True

    def validate_for_mode(self, mode: ExecutionMode, *, has_strong_isolation: bool) -> tuple[bool, str]:
        if mode == "untrusted_repository" and not has_strong_isolation:
            return (
                False,
                "UNTRUSTED_REPOSITORY execution requires gVisor (runsc) or a dedicated microVM backend. "
                "Ordinary Docker is not permitted as a fallback.",
            )
        if self.privileged or self.mount_docker_socket or self.pass_host_secrets:
            return False, "Security policy violation: privileged, docker socket, or host secrets forbidden."
        return True, "Policy validated."

    def docker_flags(self, limits: ResourceLimits) -> list[str]:
        return [
            "--user", "65534:65534",
            "--network", "none",
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--pids-limit", str(limits.pids_limit),
            "--cpus", str(limits.cpus),
            "--memory", f"{limits.memory_mb}m",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=128m",
        ]


@dataclass(frozen=True)
class RuntimeEnvironment:
    env_id: str
    language: str
    build_system: str
    test_framework: str
    image: str
    supported_commands: tuple[str, ...]


TRUSTED_ENVIRONMENTS: dict[str, RuntimeEnvironment] = {
    "java-maven-junit": RuntimeEnvironment(
        env_id="java-maven-junit",
        language="Java",
        build_system="maven",
        test_framework="junit",
        image="maven:3.9-eclipse-temurin-21",
        supported_commands=("mvn -o test",),
    ),
    "node-vitest": RuntimeEnvironment(
        env_id="node-vitest",
        language="TypeScript",
        build_system="npm",
        test_framework="vitest",
        image="node:20-alpine",
        supported_commands=("npx --offline vitest run --reporter=json",),
    ),
    "node-jest": RuntimeEnvironment(
        env_id="node-jest",
        language="JavaScript",
        build_system="npm",
        test_framework="jest",
        image="node:20-alpine",
        supported_commands=("npx --offline jest --json",),
    ),
}


def detect_build_environment(file_paths: set[str]) -> RuntimeEnvironment | None:
    """Safely detect supported runtime/build system from file manifest presence (never executes scripts)."""
    lower = {p.lower().replace("\\", "/") for p in file_paths}
    if any(p == "pom.xml" or p.endswith("/pom.xml") for p in lower):
        return TRUSTED_ENVIRONMENTS["java-maven-junit"]
    if any(p == "package.json" or p.endswith("/package.json") for p in lower):
        if any("vitest" in p for p in lower):
            return TRUSTED_ENVIRONMENTS["node-vitest"]
        return TRUSTED_ENVIRONMENTS["node-jest"]
    return None
