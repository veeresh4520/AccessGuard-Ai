"""Deterministic unified diff hunk parser for GitHub-compatible inline comment line mapping."""

from __future__ import annotations

import re

from app.github_integration.schemas import DiffFileSchema

_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def extract_valid_right_lines(patch: str) -> list[int]:
    """Return sorted new-file (RIGHT side) line numbers present in changed hunks."""
    valid: list[int] = []
    new_line = 0
    in_hunk = False
    for raw in (patch or "").splitlines():
        m = _HUNK_HEADER_RE.match(raw)
        if m:
            new_line = int(m.group(2))
            in_hunk = True
            continue
        if not in_hunk:
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            valid.append(new_line)
            new_line += 1
        elif raw.startswith("-") and not raw.startswith("---"):
            continue
        elif raw.startswith(" "):
            valid.append(new_line)
            new_line += 1
    return valid


def parse_github_pr_files(files_payload: list[dict], *, max_patch_chars: int = 20000) -> list[DiffFileSchema]:
    """Normalize GitHub pulls/{n}/files entries including binary, renamed, and truncated diffs."""
    parsed: list[DiffFileSchema] = []
    for item in files_payload:
        filename = str(item.get("filename") or "")
        if not filename:
            continue
        status_raw = str(item.get("status") or "modified").lower()
        patch = str(item.get("patch") or "")
        truncated = len(patch) > max_patch_chars
        if truncated:
            patch = patch[:max_patch_chars]
        if not patch and status_raw != "removed" and status_raw != "renamed":
            status = "binary"
        elif status_raw == "removed":
            status = "deleted"
        elif status_raw in {"added", "modified", "renamed"}:
            status = status_raw  # type: ignore[assignment]
        else:
            status = "modified"
        parsed.append(
            DiffFileSchema(
                path=filename,
                previous_path=item.get("previous_filename"),
                status=status,  # type: ignore[arg-type]
                additions=int(item.get("additions") or 0),
                deletions=int(item.get("deletions") or 0),
                valid_right_lines=extract_valid_right_lines(patch),
                truncated=truncated,
                patch=patch,
            )
        )
    return parsed
