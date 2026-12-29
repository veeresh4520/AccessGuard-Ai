"""Deterministic unified diff generator and safe `git apply --check` verifier."""

from __future__ import annotations

import difflib
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app.patches.validator import CandidateFile


@dataclass
class FileDiffStats:
    file_path: str
    diff: str
    lines_added: int
    lines_removed: int


@dataclass
class UnifiedDiffResult:
    unified_diff: str
    total_added: int
    total_removed: int
    file_stats: dict[str, FileDiffStats]


def generate_unified_diff(
    candidate_files: dict[str, CandidateFile],
    *,
    context_lines: int = 3,
) -> UnifiedDiffResult:
    chunks: list[str] = []
    file_stats: dict[str, FileDiffStats] = {}
    total_added = 0
    total_removed = 0

    for rel_path in sorted(candidate_files):
        cf = candidate_files[rel_path]
        orig_lines = cf.original_text.splitlines(keepends=True)
        cand_lines = cf.candidate_text.splitlines(keepends=True)
        diff_lines = list(
            difflib.unified_diff(
                orig_lines,
                cand_lines,
                fromfile=f"a/{rel_path}",
                tofile=f"b/{rel_path}",
                n=context_lines,
            )
        )
        # Ensure clean newline termination for `git apply` when files lack trailing newline
        norm_lines: list[str] = []
        for ln in diff_lines:
            if not ln.endswith("\n"):
                norm_lines.append(ln + "\n\\ No newline at end of file\n")
            else:
                norm_lines.append(ln)

        added = sum(1 for ln in norm_lines if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in norm_lines if ln.startswith("-") and not ln.startswith("---"))
        total_added += added
        total_removed += removed
        diff_text = "".join(norm_lines)
        chunks.append(diff_text)
        file_stats[rel_path] = FileDiffStats(
            file_path=rel_path,
            diff=diff_text,
            lines_added=added,
            lines_removed=removed,
        )

    return UnifiedDiffResult(
        unified_diff="".join(chunks),
        total_added=total_added,
        total_removed=total_removed,
        file_stats=file_stats,
    )


def check_patch_with_git_apply(
    candidate_files: dict[str, CandidateFile],
    unified_diff: str,
    *,
    timeout_seconds: int = 10,
) -> tuple[str, str]:
    """Verify patch applicability using `git apply --check` on an isolated temp copy (never touches snapshot)."""
    git_bin = shutil.which("git")
    if not git_bin:
        return "skipped", "git binary not available."
    if not unified_diff.strip():
        return "skipped", "Empty diff."

    with tempfile.TemporaryDirectory(prefix="ag_patch_chk_") as tmp:
        tmp_root = Path(tmp)
        for rel_path, cf in candidate_files.items():
            dest = (tmp_root / rel_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.resolve().relative_to(tmp_root.resolve())
            dest.write_bytes(cf.original_bytes)
        patch_file = tmp_root / ".ag_check.patch"
        # Write exact LF bytes so Windows text-mode CRLF translation never breaks git apply
        patch_file.write_bytes(unified_diff.encode("utf-8"))

        try:
            # Init an isolated repo root so git apply never walks up to a parent .git directory
            subprocess.run(
                [git_bin, "init", "-q"],
                cwd=str(tmp_root),
                capture_output=True,
                timeout=timeout_seconds,
                shell=False,
                check=False,
            )
            proc = subprocess.run(
                [git_bin, "apply", "--check", str(patch_file)],
                cwd=str(tmp_root),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                shell=False,
                check=False,
            )
            if proc.returncode == 0:
                return "passed", "git apply --check succeeded on isolated copy."
            return "failed", (proc.stderr or "git apply --check failed.").strip()[:400]
        except (OSError, subprocess.SubprocessError) as exc:
            return "failed", f"git apply --check error: {type(exc).__name__}"
