"""Deterministic, non-LLM patch edit validator & in-memory applicator.

Never mutates original snapshot files. Strictly enforces path safety, dotfiles,
sensitive/binary blocks, SHA-256 hash matching, exact original text matching,
no overlapping/duplicate edits, and CRLF/LF/trailing-newline preservation.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from app.patches.schemas import StructuredEdit

MAX_CHANGED_FILES = 10
MAX_EDIT_CHARS = 50_000


def norm_rel_path(path: str) -> str:
    """Safely normalize relative paths while preserving dotfiles like `.env`."""
    p = (path or "").replace("\\", "/")
    while p.startswith("./"):
        p = p.removeprefix("./")
    return p


@dataclass
class EditValidationResult:
    edit: StructuredEdit
    valid: bool
    reason: str


@dataclass
class CandidateFile:
    file_path: str
    original_bytes: bytes
    original_text: str
    candidate_text: str
    original_hash: str
    candidate_hash: str


@dataclass
class PatchValidationOutcome:
    valid: bool
    errors: list[str] = field(default_factory=list)
    edit_results: list[EditValidationResult] = field(default_factory=list)
    candidate_files: dict[str, CandidateFile] = field(default_factory=dict)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_and_apply_edits(
    *,
    edits: list[StructuredEdit],
    snapshot_root: Path,
    indexed_files: dict[str, dict],  # rel_path -> {is_sensitive, is_binary, sha256_hash}
    max_changed_files: int = MAX_CHANGED_FILES,
) -> PatchValidationOutcome:
    """Validate all edits deterministically and apply to in-memory copies ONLY."""
    if not edits:
        return PatchValidationOutcome(valid=False, errors=["No structured edits were provided."])

    root_resolved = snapshot_root.resolve()
    errors: list[str] = []
    edit_results: list[EditValidationResult] = []
    edits_by_file: dict[str, list[StructuredEdit]] = {}

    for edit in edits:
        norm = norm_rel_path(edit.file_path)
        if not norm or norm.startswith("/") or ".." in Path(norm).parts or ":" in Path(norm).parts[0]:
            msg = f"Unsafe or absolute file path rejected: '{edit.file_path}'."
            errors.append(msg)
            edit_results.append(EditValidationResult(edit, False, msg))
            continue

        if len(edit.replacement_text) > MAX_EDIT_CHARS or len(edit.expected_original_text) > MAX_EDIT_CHARS:
            msg = f"Edit exceeds maximum allowed size ({MAX_EDIT_CHARS} chars)."
            errors.append(msg)
            edit_results.append(EditValidationResult(edit, False, msg))
            continue

        if edit.end_line < edit.start_line:
            msg = f"Invalid line range {edit.start_line}-{edit.end_line} in '{norm}'."
            errors.append(msg)
            edit_results.append(EditValidationResult(edit, False, msg))
            continue

        meta = indexed_files.get(norm)
        if meta is None:
            msg = f"File '{norm}' does not exist in the indexed snapshot."
            errors.append(msg)
            edit_results.append(EditValidationResult(edit, False, msg))
            continue
        if meta.get("is_sensitive"):
            msg = f"Refusing to generate patch for sensitive file '{norm}'."
            errors.append(msg)
            edit_results.append(EditValidationResult(edit, False, msg))
            continue
        if meta.get("is_binary"):
            msg = f"Refusing to patch binary file '{norm}'."
            errors.append(msg)
            edit_results.append(EditValidationResult(edit, False, msg))
            continue

        full = snapshot_root / norm
        # Check leaf AND all intermediate ancestor components for symlinks
        cur = snapshot_root
        has_symlink = False
        for part in Path(norm).parts:
            cur = cur / part
            if cur.is_symlink():
                has_symlink = True
                break
        if has_symlink:
            msg = f"Refusing to patch symlink path '{norm}'."
            errors.append(msg)
            edit_results.append(EditValidationResult(edit, False, msg))
            continue
        resolved = full.resolve()
        try:
            resolved.relative_to(root_resolved)
        except ValueError:
            msg = f"Path escapes snapshot root: '{norm}'."
            errors.append(msg)
            edit_results.append(EditValidationResult(edit, False, msg))
            continue
        if not resolved.is_file():
            msg = f"File '{norm}' missing from snapshot storage."
            errors.append(msg)
            edit_results.append(EditValidationResult(edit, False, msg))
            continue

        edits_by_file.setdefault(norm, []).append(edit.model_copy(update={"file_path": norm}))

    if len(edits_by_file) > max_changed_files:
        errors.append(f"Patch touches {len(edits_by_file)} files, exceeding limit of {max_changed_files}.")

    candidate_files: dict[str, CandidateFile] = {}
    for norm, file_edits in sorted(edits_by_file.items()):
        resolved = (snapshot_root / norm).resolve()
        try:
            orig_bytes = resolved.read_bytes()
            orig_text = orig_bytes.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            msg = f"Cannot decode '{norm}' as UTF-8: {type(exc).__name__}."
            errors.append(msg)
            for e in file_edits:
                edit_results.append(EditValidationResult(e, False, msg))
            continue

        actual_hash = _sha256_bytes(orig_bytes)
        lines = orig_text.splitlines(keepends=True)
        # Sort edits ascending to detect duplicates & overlaps deterministically
        ordered = sorted(file_edits, key=lambda e: (e.start_line, e.end_line))

        valid_file_edits: list[StructuredEdit] = []
        last_end = 0
        for e in ordered:
            if e.expected_file_hash.lower() != actual_hash.lower():
                msg = f"SHA-256 mismatch for '{norm}' (expected {e.expected_file_hash[:12]}, actual {actual_hash[:12]})."
                errors.append(msg)
                edit_results.append(EditValidationResult(e, False, msg))
                continue
            if e.start_line > max(1, len(lines)) or e.end_line > max(1, len(lines)):
                msg = f"Line range {e.start_line}-{e.end_line} out of bounds for '{norm}' ({len(lines)} lines)."
                errors.append(msg)
                edit_results.append(EditValidationResult(e, False, msg))
                continue
            if e.start_line <= last_end:
                msg = f"Overlapping or duplicate edit at lines {e.start_line}-{e.end_line} in '{norm}'."
                errors.append(msg)
                edit_results.append(EditValidationResult(e, False, msg))
                continue

            slice_with_ends = "".join(lines[e.start_line - 1 : e.end_line])
            slice_no_trail = slice_with_ends.rstrip("\r\n")
            expected_norm = e.expected_original_text.replace("\r\n", "\n").rstrip("\n")
            actual_norm = slice_no_trail.replace("\r\n", "\n")
            if expected_norm != actual_norm:
                msg = f"Original source mismatch at '{norm}:{e.start_line}-{e.end_line}'."
                errors.append(msg)
                edit_results.append(EditValidationResult(e, False, msg))
                continue

            last_end = e.end_line
            valid_file_edits.append(e)
            edit_results.append(EditValidationResult(e, True, "Validated exact source & hash."))

        if len(valid_file_edits) != len(file_edits):
            continue

        # Apply edits from bottom to top so earlier line numbers stay exact
        newline_style = "\r\n" if "\r\n" in orig_text else "\n"
        had_trailing_nl = orig_text.endswith(("\n", "\r\n"))
        new_lines = list(lines)
        for e in sorted(valid_file_edits, key=lambda x: x.start_line, reverse=True):
            if e.replacement_text == "":
                rep_with_ends: list[str] = []
            else:
                rep_lines = e.replacement_text.replace("\r\n", "\n").split("\n")
                rep_with_ends = [ln + newline_style for ln in rep_lines]
                # Preserve missing trailing newline when replacing the last line of a file without one
                if e.end_line == len(new_lines) and not had_trailing_nl and rep_with_ends:
                    rep_with_ends[-1] = rep_with_ends[-1].rstrip("\r\n")
            new_lines[e.start_line - 1 : e.end_line] = rep_with_ends

        candidate_text = "".join(new_lines)
        candidate_files[norm] = CandidateFile(
            file_path=norm,
            original_bytes=orig_bytes,
            original_text=orig_text,
            candidate_text=candidate_text,
            original_hash=actual_hash,
            candidate_hash=_sha256_text(candidate_text),
        )

    return PatchValidationOutcome(
        valid=len(errors) == 0 and len(candidate_files) > 0,
        errors=errors,
        edit_results=edit_results,
        candidate_files=candidate_files,
    )
