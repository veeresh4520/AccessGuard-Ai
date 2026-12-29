"""Orchestrates deterministic baseline + optional external CLI scanners safely."""

from __future__ import annotations

from pathlib import Path

from app.scanners.base import ScannerRunResult
from app.scanners.builtin_scanner import run_builtin_scanner
from app.scanners.cli_scanners import run_gitleaks, run_osv_scanner, run_semgrep


def run_all_scanners(
    snapshot_root: Path,
    eligible_files: list[str],
    *,
    timeout_seconds: int = 60,
    enabled: bool = True,
) -> list[ScannerRunResult]:
    if not enabled:
        return []
    if not snapshot_root.is_dir():
        return [
            ScannerRunResult(
                scanner="accessguard_builtin",
                version="1.0.0",
                status="failed",
                error="Snapshot storage directory is unavailable.",
            )
        ]

    results: list[ScannerRunResult] = [run_builtin_scanner(snapshot_root, eligible_files)]
    for runner in (run_semgrep, run_gitleaks, run_osv_scanner):
        try:
            results.append(runner(snapshot_root, timeout_seconds=timeout_seconds))
        except Exception as exc:  # pragma: no cover - defensive isolation
            results.append(
                ScannerRunResult(
                    scanner=runner.__name__.removeprefix("run_"),
                    version="unknown",
                    status="failed",
                    error=f"Unexpected scanner error: {type(exc).__name__}",
                )
            )
    return results
