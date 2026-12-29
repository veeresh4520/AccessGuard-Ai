import json
from pathlib import Path, PurePosixPath
from typing import Any


def detect_frameworks(repo_root: Path, relative_paths: list[str]) -> list[dict[str, Any]]:
    """Deterministically detect frameworks from manifests & configs without executing code."""
    detected: dict[str, dict[str, Any]] = {}

    def _add(name: str, confidence: str, manifest_path: str, evidence: str) -> None:
        if name not in detected or confidence == "confirmed":
            detected[name] = {
                "name": name,
                "confidence": confidence,
                "manifest_path": manifest_path,
                "evidence": evidence,
            }

    for rel in relative_paths:
        p = PurePosixPath(rel)
        lower_name = p.name.lower()
        file_path = repo_root / rel
        if not file_path.is_file() or file_path.is_symlink():
            continue

        if lower_name == "package.json":
            _inspect_package_json(file_path, rel, _add)
        elif lower_name == "pom.xml":
            _add("Maven", "confirmed", rel, "pom.xml present")
            _inspect_text_manifest(file_path, rel, [("Spring Boot", "spring-boot")], _add)
        elif lower_name in {"build.gradle", "build.gradle.kts"}:
            _add("Gradle", "confirmed", rel, f"{p.name} present")
            _inspect_text_manifest(file_path, rel, [("Spring Boot", "spring-boot")], _add)
        elif lower_name in {"next.config.js", "next.config.ts", "next.config.mjs"}:
            _add("Next.js", "heuristic", rel, f"{p.name} present")
        elif lower_name == "tsconfig.json":
            _add("TypeScript", "confirmed", rel, "tsconfig.json present")
        elif lower_name == "requirements.txt":
            _inspect_text_manifest(
                file_path,
                rel,
                [("FastAPI", "fastapi"), ("Django", "django"), ("Flask", "flask")],
                _add,
            )
        elif lower_name == "pyproject.toml":
            _inspect_text_manifest(
                file_path,
                rel,
                [("FastAPI", "fastapi"), ("Django", "django"), ("Flask", "flask")],
                _add,
            )
        elif lower_name == "dockerfile" or lower_name in {"docker-compose.yml", "docker-compose.yaml"}:
            _add("Docker", "confirmed", rel, f"{p.name} present")

    return sorted(detected.values(), key=lambda x: x["name"])


def _inspect_package_json(file_path: Path, rel: str, add) -> None:
    try:
        if file_path.stat().st_size > 1_000_000:
            return
        raw = file_path.read_text(encoding="utf-8", errors="replace")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return
    except (OSError, json.JSONDecodeError):
        return

    add("Node.js", "confirmed", rel, "package.json present")
    deps: dict[str, Any] = {}
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        section = data.get(key)
        if isinstance(section, dict):
            deps.update(section)

    checks = [
        ("next", "Next.js"),
        ("react", "React"),
        ("express", "Express.js"),
        ("typescript", "TypeScript"),
    ]
    for dep_name, framework in checks:
        if dep_name in deps:
            add(framework, "confirmed", rel, f"dependency '{dep_name}' in package.json")


def _inspect_text_manifest(
    file_path: Path,
    rel: str,
    markers: list[tuple[str, str]],
    add,
) -> None:
    try:
        if file_path.stat().st_size > 1_000_000:
            return
        content = file_path.read_text(encoding="utf-8", errors="replace").lower()
    except OSError:
        return
    for framework, needle in markers:
        if needle in content:
            add(framework, "confirmed", rel, f"'{needle}' found in {rel}")
