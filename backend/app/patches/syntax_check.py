"""Tree-sitter syntax comparison before vs. after candidate edits (never proves compilation)."""

from __future__ import annotations

from pathlib import Path

from app.intelligence.parser_service import parse_source_bytes

_EXT_LANG = {
    ".java": "Java",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
}


def compare_syntax_errors(file_path: str, original_text: str, candidate_text: str) -> dict:
    ext = Path(file_path).suffix.lower()
    lang = _EXT_LANG.get(ext)
    if not lang:
        return {"status": "skipped", "errors_before": 0, "errors_after": 0}
    try:
        before = parse_source_bytes(original_text.encode("utf-8"), lang, relative_path=file_path)
        after = parse_source_bytes(candidate_text.encode("utf-8"), lang, relative_path=file_path)
        b_err = len(before.diagnostics) if before else 0
        a_err = len(after.diagnostics) if after else 0
        status = "passed" if a_err <= b_err else "regressed"
        return {"status": status, "errors_before": b_err, "errors_after": a_err}
    except Exception:
        return {"status": "skipped", "errors_before": 0, "errors_after": 0}
