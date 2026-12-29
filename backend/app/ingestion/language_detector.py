from collections import defaultdict
from pathlib import PurePosixPath
from typing import Any

_EXTENSION_MAP: dict[str, str] = {
    ".java": "Java",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".tsx": "TypeScript",
    ".py": "Python",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "CSS",
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".xml": "XML",
    ".sql": "SQL",
    ".md": "Markdown",
    ".mdx": "Markdown",
    ".sh": "Shell",
    ".bash": "Shell",
    ".ps1": "Shell",
}

_FILENAME_MAP: dict[str, str] = {
    "dockerfile": "Docker",
    "makefile": "Shell",
}


def detect_language(relative_path: str) -> str:
    p = PurePosixPath(relative_path)
    by_name = _FILENAME_MAP.get(p.name.lower())
    if by_name:
        return by_name
    return _EXTENSION_MAP.get(p.suffix.lower(), "Other")


def compute_language_stats(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compute language distribution using non-excluded source bytes.

    Percentage formula: (bytes_for_language / total_source_bytes) * 100.
    Falls back to file count share if total_source_bytes is 0.
    """
    bytes_by_lang: dict[str, int] = defaultdict(int)
    counts_by_lang: dict[str, int] = defaultdict(int)

    for f in files:
        if f["is_excluded"]:
            continue
        lang = f["language"]
        bytes_by_lang[lang] += f["size_bytes"]
        counts_by_lang[lang] += 1

    total_bytes = sum(bytes_by_lang.values())
    total_files = sum(counts_by_lang.values())
    if total_files == 0:
        return []

    stats = []
    for lang, count in counts_by_lang.items():
        byte_count = bytes_by_lang[lang]
        if total_bytes > 0:
            percent = round((byte_count / total_bytes) * 100, 2)
        else:
            percent = round((count / total_files) * 100, 2)
        stats.append({
            "language": lang,
            "file_count": count,
            "bytes": byte_count,
            "percentage": percent,
        })

    stats.sort(key=lambda item: (-item["bytes"], -item["file_count"], item["language"]))
    return stats
