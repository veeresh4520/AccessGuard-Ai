"""Deterministic evidence validation & fingerprinting outside the LLM.

Guarantees fabricated file paths or out-of-bounds line numbers never become persisted findings.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from app.agents.schemas import CandidateFindingSchema


def compute_finding_fingerprint(finding: CandidateFindingSchema) -> str:
    norm_path = finding.relative_path.replace("\\", "/").lstrip("./").lower()
    norm_cat = finding.category.strip().lower()
    norm_cause = re.sub(r"\s+", " ", (finding.title + " " + finding.root_cause[:120]).strip().lower())
    raw = f"{norm_path}:{finding.start_line}:{finding.end_line}:{norm_cat}:{norm_cause}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def validate_candidate_against_snapshot(
    finding: CandidateFindingSchema,
    snapshot_root: Path | None,
    known_files: set[str],
) -> tuple[bool, str, str]:
    """Validate file existence, line range, and excerpt consistency.

    Returns (is_valid, reason, verified_excerpt).
    """
    norm_path = finding.relative_path.replace("\\", "/").lstrip("./")
    if norm_path not in known_files:
        return False, f"File '{norm_path}' does not exist in snapshot.", ""

    if finding.end_line < finding.start_line:
        return False, f"Invalid line range {finding.start_line}-{finding.end_line}.", ""

    verified_excerpt = finding.original_excerpt[:1500]
    if snapshot_root is not None:
        full_path = (snapshot_root / norm_path).resolve()
        try:
            full_path.relative_to(snapshot_root.resolve())
        except ValueError:
            return False, "File path escapes snapshot workspace.", ""
        if not full_path.is_file():
            return False, f"File '{norm_path}' is missing on snapshot storage.", ""
        try:
            lines = full_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return False, "Unable to read snapshot file for validation.", ""
        if finding.start_line > max(1, len(lines)):
            return False, f"Start line {finding.start_line} exceeds file length ({len(lines)}).", ""
        clamped_end = min(finding.end_line, len(lines))
        slice_text = "\n".join(lines[finding.start_line - 1 : clamped_end])
        if not verified_excerpt or "[REDACTED]" in verified_excerpt:
            verified_excerpt = verified_excerpt if "[REDACTED]" in verified_excerpt else slice_text[:1500]
        else:
            # Verify at least one significant line/token overlaps to catch hallucinated excerpts
            sig_tokens = [t for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", verified_excerpt)][:6]
            if sig_tokens and not any(t.lower() in slice_text.lower() for t in sig_tokens):
                # Allow slight line drift (+/- 3 lines) only when file exists; still record actual bytes
                window_start = max(0, finding.start_line - 4)
                window_end = min(len(lines), clamped_end + 3)
                window_text = "\n".join(lines[window_start:window_end])
                if not any(t.lower() in window_text.lower() for t in sig_tokens):
                    return False, "Cited excerpt does not match source code at the reported location.", ""
                verified_excerpt = slice_text[:1500]

    return True, "Validated against snapshot source.", verified_excerpt


def deduplicate_findings(
    candidates: list[CandidateFindingSchema],
) -> tuple[list[CandidateFindingSchema], list[tuple[CandidateFindingSchema, str]]]:
    """Deduplicate findings by normalized (path, overlapping line, category) WITHOUT merging unrelated issues."""
    kept: list[CandidateFindingSchema] = []
    duplicates: list[tuple[CandidateFindingSchema, str]] = []
    seen_fp: dict[str, CandidateFindingSchema] = {}

    for cand in candidates:
        fp = cand.fingerprint or compute_finding_fingerprint(cand)
        cand.fingerprint = fp
        if fp in seen_fp:
            existing = seen_fp[fp]
            # Merge scanner provenance if the existing finding came from an agent
            if cand.scanner_evidence:
                existing.scanner_evidence = existing.scanner_evidence + cand.scanner_evidence
            duplicates.append((cand, f"Exact duplicate of fingerprint {fp[:12]}"))
            continue

        # Check same file + same category + overlapping lines (NOT different categories on same line)
        merged = False
        for existing in kept:
            ex_path = existing.relative_path.replace("\\", "/").lstrip("./")
            cand_path = cand.relative_path.replace("\\", "/").lstrip("./")
            if (
                ex_path == cand_path
                and existing.category.lower() == cand.category.lower()
                and not (cand.end_line < existing.start_line or cand.start_line > existing.end_line)
            ):
                if cand.scanner_evidence:
                    existing.scanner_evidence = existing.scanner_evidence + cand.scanner_evidence
                duplicates.append((cand, f"Overlapping {cand.category} finding merged with {existing.fingerprint[:12]}"))
                merged = True
                break
        if merged:
            continue

        seen_fp[fp] = cand
        kept.append(cand)

    return kept, duplicates


def summarize_coverage(
    *,
    eligible_files: list[str],
    scanner_results: list[dict[str, Any]],
    reviewed_files: set[str],
    skipped_files: list[str] | None = None,
    llm_enabled: bool = False,
    limitations: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "eligible_files": len(eligible_files),
        "scanner_covered_files": max((int(s.get("files_scanned") or 0) for s in scanner_results), default=0),
        "agent_reviewed_files": len(reviewed_files),
        "skipped_files": len(skipped_files or []),
        "llm_reasoning_active": llm_enabled,
        "scanners": [
            {
                "scanner": s.get("scanner"),
                "status": s.get("status"),
                "findings_count": len(s.get("findings") or []),
                "error": s.get("error"),
            }
            for s in scanner_results
        ],
        "limitations": limitations
        or [
            "Static analysis only — no runtime code execution or dynamic reproduction performed.",
            "Absence of findings does not guarantee the repository is bug-free or secure.",
        ],
    }
