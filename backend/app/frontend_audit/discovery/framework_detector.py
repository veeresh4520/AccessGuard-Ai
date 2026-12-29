"""Deterministic frontend framework detection from Phase 2/3 SourceFile records."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.frontend_audit.schemas.frontend_audit import FrameworkDetectionResult
from app.models.source_file import SourceFile


def detect_frontend_framework(db: Session, snapshot_id: uuid.UUID) -> FrameworkDetectionResult:
    files = list(
        db.execute(
            select(SourceFile.relative_path, SourceFile.file_name)
            .where(SourceFile.snapshot_id == snapshot_id, SourceFile.is_excluded.is_(False))
            .limit(1000)
        ).all()
    )
    paths = [r[0].replace("\\", "/") for r in files]
    lower_set = {p.lower() for p in paths}

    evidence: list[str] = []
    styling: list[str] = []
    if any(p.endswith("tailwind.config.ts") or p.endswith("tailwind.config.js") for p in lower_set):
        styling.append("Tailwind CSS")
    if any(p.endswith(".css") or p.endswith(".scss") for p in lower_set):
        styling.append("CSS")

    pages = [p for p in paths if p.endswith(("/page.tsx", "/page.jsx", "/page.ts", "/page.js"))]
    layouts = [p for p in paths if p.endswith(("/layout.tsx", "/layout.jsx"))]
    html_files = [p for p in paths if p.lower().endswith(".html")]

    if any("next.config." in p for p in lower_set) or pages:
        evidence.append("Detected Next.js config or App Router page files.")
        return FrameworkDetectionResult(
            framework="Next.js",
            supported=True,
            build_system="next",
            entry_points=pages[:5],
            layout_components=layouts[:10],
            page_components=pages[:30],
            styling_systems=styling,
            evidence=evidence,
        )
    if any("vite.config." in p for p in lower_set):
        evidence.append("Detected Vite configuration file.")
        return FrameworkDetectionResult(
            framework="Vite",
            supported=True,
            build_system="vite",
            entry_points=html_files[:5],
            page_components=[p for p in paths if p.endswith((".tsx", ".jsx"))][:20],
            styling_systems=styling,
            evidence=evidence,
        )
    if any(p.endswith((".tsx", ".jsx")) for p in lower_set):
        evidence.append("Detected React JSX/TSX source files.")
        return FrameworkDetectionResult(
            framework="React",
            supported=True,
            build_system="unknown",
            page_components=[p for p in paths if p.endswith((".tsx", ".jsx"))][:20],
            styling_systems=styling,
            evidence=evidence,
        )
    if html_files:
        evidence.append("Detected static HTML files.")
        return FrameworkDetectionResult(
            framework="Static HTML/CSS",
            supported=True,
            build_system="static",
            entry_points=html_files[:5],
            page_components=html_files[:30],
            styling_systems=styling,
            evidence=evidence,
        )
    return FrameworkDetectionResult(
        framework="unknown",
        supported=False,
        evidence=["No supported frontend framework files detected in snapshot."],
    )
