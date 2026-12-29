from pathlib import PurePosixPath

EXCLUDED_DIRS: dict[str, str] = {
    ".git": "VCS metadata directory",
    "node_modules": "Installed JavaScript dependencies",
    ".next": "Next.js build output",
    "dist": "Build output directory",
    "build": "Build output directory",
    "target": "Maven/Gradle build output",
    "coverage": "Test coverage output",
    "__pycache__": "Python bytecode cache",
    ".venv": "Python virtual environment",
    "venv": "Python virtual environment",
    "vendor": "Vendored dependencies",
    ".idea": "IDE configuration cache",
    ".vscode": "IDE configuration cache",
    ".pytest_cache": "Pytest cache",
    ".ruff_cache": "Ruff cache",
}

EXCLUDED_EXTENSIONS: dict[str, str] = {
    ".class": "Compiled Java bytecode",
    ".jar": "Compiled Java archive",
    ".war": "Compiled Java archive",
    ".pyc": "Compiled Python bytecode",
    ".pyo": "Compiled Python bytecode",
    ".so": "Compiled native library",
    ".dll": "Compiled native library",
    ".exe": "Executable binary",
    ".png": "Binary image media",
    ".jpg": "Binary image media",
    ".jpeg": "Binary image media",
    ".gif": "Binary image media",
    ".webp": "Binary image media",
    ".ico": "Binary icon media",
    ".mp4": "Binary video media",
    ".mp3": "Binary audio media",
    ".wav": "Binary audio media",
    ".pdf": "Binary document",
    ".zip": "Nested archive",
    ".tar": "Nested archive",
    ".gz": "Nested archive",
    ".tmp": "Temporary file",
    ".log": "Log file",
}


def classify_exclusion(relative_path: str, size_bytes: int) -> tuple[bool, str | None]:
    """Return (is_excluded, exclusion_reason). Preserves tests, manifests, configs, and docs."""
    p = PurePosixPath(relative_path)
    for part in p.parts[:-1]:
        reason = EXCLUDED_DIRS.get(part)
        if reason:
            return True, reason

    ext = p.suffix.lower()
    if ext in EXCLUDED_EXTENSIONS:
        return True, EXCLUDED_EXTENSIONS[ext]

    if size_bytes > 5 * 1024 * 1024:
        return True, "Large file exceeding 5 MB analysis threshold"

    return False, None
