import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from app.ingestion.errors import IngestionError
from app.ingestion.file_filter import classify_exclusion
from app.ingestion.framework_detector import detect_frameworks
from app.ingestion.language_detector import compute_language_stats, detect_language
from app.ingestion.secret_detector import detect_sensitive_file


@dataclass
class IndexResult:
    files: list[dict[str, Any]]
    total_files: int
    source_file_count: int
    excluded_file_count: int
    total_bytes: int
    manifest_hash: str
    language_stats: list[dict[str, Any]]
    framework_metadata: list[dict[str, Any]]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _classify_text_and_lines(path: Path, size_bytes: int, max_inspect: int = 1_048_576) -> tuple[bool, str | None, int | None, str | None]:
    """Return (is_binary, encoding, line_count, text_sample_for_secret_scan)."""
    if size_bytes == 0:
        return False, "utf-8", 0, ""

    try:
        with open(path, "rb") as f:
            head = f.read(min(8192, size_bytes))
        if b"\x00" in head:
            return True, None, None, None

        if size_bytes > max_inspect:
            return False, "utf-8", None, head.decode("utf-8", errors="ignore")

        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            text = raw.decode("latin-1", errors="replace")
            encoding = "latin-1"

        line_count = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
        return False, encoding, line_count, text
    except OSError:
        return True, None, None, None


def index_repository(
    repo_root: Path,
    *,
    max_files: int = 10_000,
    max_total_bytes: int = 200 * 1024 * 1024,
    on_progress: Callable[[int, int], None] | None = None,
) -> IndexResult:
    """Walk repository workspace, hash files, classify exclusions/languages/frameworks."""
    discovered: list[tuple[str, Path]] = []
    for path in sorted(repo_root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(repo_root).as_posix()
        if rel.startswith(".git/"):
            continue
        discovered.append((rel, path))
        if len(discovered) > max_files:
            raise IngestionError(
                "too_many_files",
                f"Repository exceeds maximum allowed file count ({max_files}).",
            )

    total_files = len(discovered)
    files: list[dict[str, Any]] = []
    non_excluded_paths: list[str] = []
    total_bytes = 0
    source_count = 0
    excluded_count = 0

    for idx, (rel, path) in enumerate(discovered, start=1):
        stat = path.stat()
        size_bytes = stat.st_size
        total_bytes += size_bytes
        if total_bytes > max_total_bytes:
            raise IngestionError(
                "repo_too_large",
                "Repository content exceeds maximum allowed size limit.",
            )

        is_excluded, exclusion_reason = classify_exclusion(rel, size_bytes)
        sha256_hash = _sha256_file(path)
        language = detect_language(rel)

        is_binary, encoding, line_count, text_sample = _classify_text_and_lines(path, size_bytes)
        if not is_excluded:
            if is_binary:
                is_excluded = True
                exclusion_reason = "Binary file"
            else:
                non_excluded_paths.append(rel)

        is_sensitive, sensitive_reason = detect_sensitive_file(rel, text_sample)

        if is_excluded:
            excluded_count += 1
        else:
            source_count += 1

        files.append({
            "relative_path": rel,
            "file_name": path.name,
            "extension": path.suffix.lower(),
            "language": language,
            "size_bytes": size_bytes,
            "sha256_hash": sha256_hash,
            "is_binary": is_binary,
            "encoding": encoding,
            "line_count": line_count,
            "is_excluded": is_excluded,
            "exclusion_reason": exclusion_reason,
            "is_sensitive": is_sensitive,
            "sensitive_reason": sensitive_reason,
        })

        if on_progress and (idx % 25 == 0 or idx == total_files):
            on_progress(idx, total_files)

    # Deterministic manifest hash from sorted relative paths + sha256 + size
    manifest_h = hashlib.sha256()
    for f in sorted(files, key=lambda x: x["relative_path"]):
        manifest_h.update(f"{f['relative_path']}|{f['sha256_hash']}|{f['size_bytes']}\n".encode("utf-8"))

    lang_stats = compute_language_stats(files)
    frameworks = detect_frameworks(repo_root, non_excluded_paths)

    return IndexResult(
        files=files,
        total_files=total_files,
        source_file_count=source_count,
        excluded_file_count=excluded_count,
        total_bytes=total_bytes,
        manifest_hash=manifest_h.hexdigest(),
        language_stats=lang_stats,
        framework_metadata=frameworks,
    )
