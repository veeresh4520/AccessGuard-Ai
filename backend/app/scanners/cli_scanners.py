"""Safe CLI adapters for Semgrep, Gitleaks, and OSV-Scanner.

Never uses shell=True, enforces strict timeouts, never runs repo-provided configs,
and honestly reports `unavailable` when optional binaries are not installed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

from app.scanners.base import ScannerFinding, ScannerRunResult


def _map_semgrep_severity(raw: str) -> str:
    r = (raw or "").upper()
    if r == "ERROR":
        return "high"
    if r == "WARNING":
        return "medium"
    return "informational"


def _tool_version(binary: str, args: list[str]) -> str:
    try:
        out = subprocess.run(
            [binary, *args],
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
            check=False,
        )
        return (out.stdout or out.stderr or "unknown").strip().splitlines()[0][:60]
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def run_semgrep(snapshot_root: Path, *, timeout_seconds: int = 60) -> ScannerRunResult:
    binary = shutil.which("semgrep")
    if not binary:
        return ScannerRunResult(
            scanner="semgrep",
            version="unavailable",
            status="unavailable",
            error="semgrep CLI is not installed in this environment.",
        )

    t0 = time.perf_counter()
    version = _tool_version(binary, ["--version"])
    cmd = [
        binary,
        "scan",
        "--config",
        "p/default",
        "--json",
        "--quiet",
        "--no-git-ignore",
        "--timeout",
        str(min(timeout_seconds, 30)),
        str(snapshot_root),
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(snapshot_root),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        data = json.loads(proc.stdout or "{}")
    except subprocess.TimeoutExpired:
        return ScannerRunResult(
            scanner="semgrep",
            version=version,
            status="failed",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            error="semgrep timed out.",
        )
    except (OSError, json.JSONDecodeError) as exc:
        return ScannerRunResult(
            scanner="semgrep",
            version=version,
            status="failed",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            error=f"semgrep execution failed: {type(exc).__name__}",
        )

    findings: list[ScannerFinding] = []
    for item in data.get("results", []):
        path = str(item.get("path") or "")
        try:
            rel = str(Path(path).resolve().relative_to(snapshot_root.resolve())).replace("\\", "/")
        except ValueError:
            rel = path.replace("\\", "/")
        start_line = int((item.get("start") or {}).get("line") or 1)
        end_line = int((item.get("end") or {}).get("line") or start_line)
        extra = item.get("extra") or {}
        findings.append(
            ScannerFinding(
                scanner="semgrep",
                rule_id=str(item.get("check_id") or "semgrep_rule"),
                category="security",
                severity=_map_semgrep_severity(str(extra.get("severity") or "")),  # type: ignore[arg-type]
                title=str(item.get("check_id") or "Semgrep finding")[:180],
                message=str(extra.get("message") or "")[:500],
                relative_path=rel,
                start_line=start_line,
                end_line=end_line,
                excerpt=str(extra.get("lines") or "")[:300],
                confidence="medium",
                metadata={"rule_source": "p/default"},
            )
        )

    return ScannerRunResult(
        scanner="semgrep",
        version=version,
        status="completed",
        findings=findings,
        files_scanned=len(data.get("paths", {}).get("scanned", [])),
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
    )


def run_gitleaks(snapshot_root: Path, *, timeout_seconds: int = 60) -> ScannerRunResult:
    binary = shutil.which("gitleaks")
    if not binary:
        return ScannerRunResult(
            scanner="gitleaks",
            version="unavailable",
            status="unavailable",
            error="gitleaks CLI is not installed in this environment.",
        )

    t0 = time.perf_counter()
    version = _tool_version(binary, ["version"])
    cmd = [
        binary,
        "detect",
        "--source",
        str(snapshot_root),
        "--no-git",
        "--redact",
        "--report-format",
        "json",
        "--report-path",
        "-",
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(snapshot_root),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        raw = (proc.stdout or "").strip()
        items = json.loads(raw) if raw.startswith("[") else []
    except subprocess.TimeoutExpired:
        return ScannerRunResult(
            scanner="gitleaks",
            version=version,
            status="failed",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            error="gitleaks timed out.",
        )
    except (OSError, json.JSONDecodeError) as exc:
        return ScannerRunResult(
            scanner="gitleaks",
            version=version,
            status="failed",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            error=f"gitleaks execution failed: {type(exc).__name__}",
        )

    findings: list[ScannerFinding] = []
    for item in items:
        rel = str(item.get("File") or "").replace("\\", "/")
        start_line = int(item.get("StartLine") or 1)
        end_line = int(item.get("EndLine") or start_line)
        findings.append(
            ScannerFinding(
                scanner="gitleaks",
                rule_id=str(item.get("RuleID") or "gitleaks_secret"),
                category="secret_exposure",
                severity="critical",
                title=f"Secret detected by Gitleaks ({item.get('RuleID', 'rule')})",
                message="Potential exposed credential detected in snapshot (value redacted).",
                relative_path=rel,
                start_line=start_line,
                end_line=end_line,
                excerpt="[REDACTED]",
                confidence="high",
                metadata={"redacted": True, "scan_mode": "no_git_snapshot", "cloud_transfer_blocked": True},
            )
        )

    return ScannerRunResult(
        scanner="gitleaks",
        version=version,
        status="completed",
        findings=findings,
        files_scanned=0,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
    )


def run_osv_scanner(snapshot_root: Path, *, timeout_seconds: int = 60) -> ScannerRunResult:
    binary = shutil.which("osv-scanner")
    if not binary:
        return ScannerRunResult(
            scanner="osv_scanner",
            version="unavailable",
            status="unavailable",
            error="osv-scanner CLI is not installed in this environment.",
        )

    t0 = time.perf_counter()
    version = _tool_version(binary, ["--version"])
    cmd = [binary, "scan", "--format", "json", "-r", str(snapshot_root)]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(snapshot_root),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        raw = (proc.stdout or "").strip()
        data = json.loads(raw) if raw.startswith("{") else {}
    except subprocess.TimeoutExpired:
        return ScannerRunResult(
            scanner="osv_scanner",
            version=version,
            status="failed",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            error="osv-scanner timed out.",
        )
    except (OSError, json.JSONDecodeError) as exc:
        return ScannerRunResult(
            scanner="osv_scanner",
            version=version,
            status="failed",
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
            error=f"osv-scanner execution failed: {type(exc).__name__}",
        )

    findings: list[ScannerFinding] = []
    for res in data.get("results", []):
        source_path = str((res.get("source") or {}).get("path") or "").replace("\\", "/")
        try:
            rel = str(Path(source_path).resolve().relative_to(snapshot_root.resolve())).replace("\\", "/")
        except ValueError:
            rel = source_path
        for pkg in res.get("packages", []):
            pkg_info = pkg.get("package") or {}
            for vuln in pkg.get("vulnerabilities", []):
                vid = str(vuln.get("id") or "OSV")
                findings.append(
                    ScannerFinding(
                        scanner="osv_scanner",
                        rule_id=vid,
                        category="dependency_vulnerability",
                        severity="high",
                        title=f"Vulnerable dependency: {pkg_info.get('name')}@{pkg_info.get('version')} ({vid})",
                        message=str(vuln.get("summary") or "Known vulnerability reported by OSV advisory database.")[:400],
                        relative_path=rel,
                        start_line=1,
                        end_line=1,
                        excerpt=f"{pkg_info.get('name')}=={pkg_info.get('version')}",
                        confidence="high",
                        metadata={"ecosystem": pkg_info.get("ecosystem"), "advisory_id": vid},
                    )
                )

    return ScannerRunResult(
        scanner="osv_scanner",
        version=version,
        status="completed",
        findings=findings,
        files_scanned=0,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
    )
