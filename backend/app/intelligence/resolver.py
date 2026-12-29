from pathlib import PurePosixPath

from app.intelligence.adapters.base import FileExtractionResult

_JS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
_JAVA_STDLIB_PREFIXES = ("java.", "javax.", "jdk.")
_NODE_STDLIB_MODULES = {
    "fs", "path", "http", "https", "crypto", "os", "stream", "util", "events", "url", "zlib", "buffer",
}


def resolve_js_import(raw_target: str, importer_path: str, all_paths: set[str]) -> tuple[str | None, str]:
    """Resolve JS/TS relative and basic @/ alias imports against snapshot files."""
    target = raw_target.strip()
    if target.startswith("node:") or target in _NODE_STDLIB_MODULES:
        return None, "stdlib"

    if not target.startswith(".") and not target.startswith("@/"):
        return None, "external"

    if target.startswith("@/"):
        candidates_base = [target[2:], f"src/{target[2:]}"]
    else:
        base_dir = PurePosixPath(importer_path).parent
        joined = _normalize_posix(base_dir / target)
        candidates_base = [joined]

    for base in candidates_base:
        if base in all_paths:
            return base, "resolved"
        for ext in _JS_EXTENSIONS:
            if f"{base}{ext}" in all_paths:
                return f"{base}{ext}", "resolved"
        for ext in _JS_EXTENSIONS:
            idx = f"{base}/index{ext}"
            if idx in all_paths:
                return idx, "resolved"

    return None, "unresolved"


def resolve_java_import(raw_target: str, class_to_path: dict[str, str], package_to_paths: dict[str, list[str]]) -> tuple[str | None, str]:
    if raw_target.startswith(_JAVA_STDLIB_PREFIXES):
        return None, "stdlib"
    if raw_target.endswith(".*"):
        pkg = raw_target[:-2]
        if pkg in package_to_paths:
            return None, "ambiguous"
        return None, "external"
    if raw_target in class_to_path:
        return class_to_path[raw_target], "resolved"
    # Check simple class name fallback
    simple = raw_target.rsplit(".", 1)[-1]
    if simple in class_to_path:
        return class_to_path[simple], "resolved"
    return None, "external"


def build_symbol_lookup(
    extractions: dict[str, FileExtractionResult],
) -> tuple[dict[str, str], dict[str, list[str]]]:
    """Return (fqn_or_simple -> relative_path, name -> [qualified_names])."""
    class_to_path: dict[str, str] = {}
    name_to_qnames: dict[str, list[str]] = {}
    for rel, ext in extractions.items():
        for sym in ext.symbols:
            if sym.symbol_type in ("class", "interface", "enum"):
                class_to_path.setdefault(sym.qualified_name, rel)
                class_to_path.setdefault(sym.name, rel)
            name_to_qnames.setdefault(sym.name, []).append(sym.qualified_name)
    return class_to_path, name_to_qnames


def _normalize_posix(path: PurePosixPath) -> str:
    parts: list[str] = []
    for part in path.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return "/".join(parts)
