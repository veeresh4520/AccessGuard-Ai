"""Deterministic architectural layer classifier (allows unknown/ambiguous)."""

from __future__ import annotations

from app.architecture.schemas.architecture import LayerType

_RULES: list[tuple[LayerType, tuple[str, ...]]] = [
    ("testing", ("/tests/", "/test/", "__tests__", ".test.", ".spec.")),
    ("configuration", ("/config/", "/core/config", "settings.", "application.yml", "application.properties")),
    ("background_processing", ("/workers/", "/jobs/", "celery", "scheduler", "worker.")),
    ("api", ("/api/", "/controllers/", "controller.", "/routes/", "/app/api/", "router.")),
    ("repository", ("/repositories/", "/repository/", "repository.", "/dao/")),
    ("persistence", ("/models/", "/entity/", "/migrations/", "schema.prisma")),
    ("service", ("/services/", "/service/", "service.")),
    ("domain", ("/domain/", "/entities/", "/valueobjects/")),
    ("integration", ("/clients/", "/adapters/", "/scanners/", "/llm/", "/providers/")),
    ("infrastructure", ("/infra/", "/infrastructure/", "/database/", "/cache/", "/sandbox/")),
    ("presentation", ("/components/", "/pages/", "page.tsx", "layout.tsx", ".jsx", ".tsx")),
]


def classify_layer(relative_path: str | None, name: str = "", override: LayerType | None = None) -> LayerType:
    if override is not None:
        return override
    raw_path = (relative_path or "").replace(chr(92), "/").strip().lower()
    norm_path = f"/{raw_path.lstrip('/')}" if raw_path else ""
    blob = f"{norm_path} {name.lower()}".strip()
    if not blob:
        return "unknown"
    matches: list[LayerType] = []
    for layer, tokens in _RULES:
        if any(tok in blob for tok in tokens):
            matches.append(layer)
    if not matches:
        return "unknown"
    # Testing and API take deterministic precedence over broad presentation (.tsx)
    if "testing" in matches:
        return "testing"
    if "api" in matches and "presentation" in matches:
        return "api"
    return matches[0]
