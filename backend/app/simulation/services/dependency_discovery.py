"""Deterministic dependency discovery reusing Phase 3 repository intelligence."""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import ApiEndpoint, CodeSymbol
from app.models.source_file import SourceFile
from app.simulation.schemas.simulation import DependencyKind, DiscoveredDependency

_SYMBOL_PATTERNS: list[tuple[DependencyKind, tuple[str, ...], str]] = [
    ("database", ("repository", "dao", "jdbc", "sqlalchemy", "session", "entitymanager", "prisma"), "Data access symbol"),
    ("cache", ("redis", "cache", "memcache"), "Cache client or decorator"),
    ("payment", ("payment", "stripe", "paypal", "razorpay", "checkout", "charge"), "Payment integration symbol"),
    ("http_client", ("httpclient", "resttemplate", "webclient", "axios", "fetch", "httpx"), "HTTP client symbol"),
    ("message_queue", ("kafka", "rabbit", "sqs", "producer", "consumer", "celery"), "Messaging/queue symbol"),
    ("background_worker", ("worker", "scheduler", "cron", "job", "task"), "Background job symbol"),
    ("auth_service", ("auth", "login", "jwt", "token", "security", "permission"), "Authentication/authorization symbol"),
    ("file_storage", ("storage", "upload", "s3", "blob", "bucket"), "File storage symbol"),
    ("transaction_boundary", ("transactional", "transaction", "commit", "rollback", "transfer", "withdraw"), "Transaction boundary"),
    ("shared_state", ("inventory", "stock", "balance", "counter", "wallet", "cart"), "Shared mutable state"),
]

_MANIFEST_PATTERNS: list[tuple[DependencyKind, tuple[str, ...], str]] = [
    ("database", ("postgres", "psycopg", "sqlalchemy", "hibernate", "schema.prisma"), "Database manifest entry"),
    ("cache", ("redis", "ioredis"), "Cache manifest entry"),
    ("external_api", ("axios", "httpx", "requests", "okhttp"), "HTTP client manifest entry"),
    ("background_worker", ("celery", "bullmq"), "Worker framework manifest entry"),
]


def _dep_id(kind: str, rel: str, name: str) -> str:
    return hashlib.sha256(f"{kind}:{rel}:{name}".encode("utf-8")).hexdigest()[:16]


def discover_dependencies(db: Session, snapshot_id: uuid.UUID) -> list[DiscoveredDependency]:
    """Discover dependencies from Phase 3 symbols, API endpoints, and manifest files.

    Clearly distinguishes `confirmed` (symbol/endpoint evidence) from `inferred` (filename/manifest).
    """
    deps: list[DiscoveredDependency] = []
    seen: set[str] = set()

    def _add(dep: DiscoveredDependency) -> None:
        if dep.id not in seen:
            seen.add(dep.id)
            deps.append(dep)

    symbols = list(
        db.execute(
            select(CodeSymbol, SourceFile.relative_path)
            .join(SourceFile, CodeSymbol.source_file_id == SourceFile.id)
            .where(CodeSymbol.snapshot_id == snapshot_id)
            .limit(400)
        ).all()
    )
    for sym, rel_path in symbols:
        blob = f"{sym.name} {sym.qualified_name or ''} {sym.signature or ''}".lower()
        for kind, keywords, note in _SYMBOL_PATTERNS:
            if any(kw in blob for kw in keywords):
                _add(
                    DiscoveredDependency(
                        id=_dep_id(kind, rel_path, sym.name),
                        kind=kind,
                        name=sym.name,
                        confidence="confirmed",
                        relative_path=rel_path,
                        start_line=sym.start_line or 1,
                        end_line=sym.end_line or sym.start_line or 1,
                        symbol_name=sym.qualified_name or sym.name,
                        evidence_note=f"{note} matched '{sym.name}'.",
                        active_usage_confirmed=True,
                    )
                )
                break

    endpoints = list(
        db.execute(
            select(ApiEndpoint, SourceFile.relative_path)
            .join(SourceFile, ApiEndpoint.source_file_id == SourceFile.id)
            .where(ApiEndpoint.snapshot_id == snapshot_id)
            .limit(100)
        ).all()
    )
    for ep, rel_path in endpoints:
        low = f"{ep.route_pattern} {ep.handler_name or ''}".lower()
        if any(k in low for k in ("pay", "order", "checkout", "transfer", "withdraw")):
            _add(
                DiscoveredDependency(
                    id=_dep_id("payment", rel_path, ep.route_pattern),
                    kind="payment",
                    name=f"{ep.http_method} {ep.route_pattern}",
                    confidence="confirmed",
                    relative_path=rel_path,
                    start_line=ep.start_line or 1,
                    end_line=ep.end_line or ep.start_line or 1,
                    symbol_name=ep.handler_name,
                    evidence_note="Financial/order API endpoint identified via Phase 3 intelligence.",
                    active_usage_confirmed=True,
                )
            )
        elif any(k in low for k in ("auth", "login", "token")):
            _add(
                DiscoveredDependency(
                    id=_dep_id("auth_service", rel_path, ep.route_pattern),
                    kind="auth_service",
                    name=f"{ep.http_method} {ep.route_pattern}",
                    confidence="confirmed",
                    relative_path=rel_path,
                    start_line=ep.start_line or 1,
                    end_line=ep.end_line or ep.start_line or 1,
                    symbol_name=ep.handler_name,
                    evidence_note="Authentication endpoint identified via Phase 3 intelligence.",
                    active_usage_confirmed=True,
                )
            )

    # Filename/manifest-only hints are explicitly marked `inferred` (never `confirmed`)
    files = list(
        db.execute(
            select(SourceFile.relative_path, SourceFile.file_name)
            .where(SourceFile.snapshot_id == snapshot_id, SourceFile.is_excluded.is_(False))
            .limit(500)
        ).all()
    )
    for rel_path, fname in files:
        low = f"{rel_path} {fname}".lower()
        for kind, keywords, note in _MANIFEST_PATTERNS:
            if any(kw in low for kw in keywords):
                _add(
                    DiscoveredDependency(
                        id=_dep_id(kind, rel_path, fname),
                        kind=kind,
                        name=fname,
                        confidence="inferred",
                        relative_path=rel_path,
                        start_line=1,
                        end_line=1,
                        evidence_note=f"{note} (filename heuristic only; runtime usage not confirmed).",
                        active_usage_confirmed=False,
                    )
                )

    return deps[:120]
