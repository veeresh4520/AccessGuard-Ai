"""Typed, permission-checked, snapshot-isolated agent tools wrapping Phase 3 & Phase 4 services."""

from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.intelligence.graph_engine import bounded_bfs_neighbors, build_dependency_graph
from app.models.intelligence import ApiEndpoint, CodeRelationship, CodeSymbol
from app.models.source_file import SourceFile
from app.retrieval.context_assembler import assemble_context
from app.retrieval.search import keyword_search, semantic_search


class AgentToolkit:
    """Bounded read-only tools scoped to ONE authorized snapshot (zero shell/network/write access)."""

    def __init__(
        self,
        db: Session,
        snapshot_id: uuid.UUID,
        snapshot_root: Path | None,
        *,
        scanner_findings: list[dict[str, Any]] | None = None,
        max_file_chars: int = 8000,
    ) -> None:
        self.db = db
        self.snapshot_id = snapshot_id
        self.snapshot_root = snapshot_root.resolve() if snapshot_root else None
        self.scanner_findings = scanner_findings or []
        self.max_file_chars = max_file_chars
        self.invocations: list[dict[str, Any]] = []

    def _log(self, tool_name: str, summary: dict[str, Any], count: int, truncated: bool, t0: float, status: str = "ok") -> None:
        self.invocations.append(
            {
                "tool_name": tool_name,
                "input_summary": summary,
                "result_count": count,
                "truncated": 1 if truncated else 0,
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
                "status": status,
            }
        )

    def list_repository_files(self, *, limit: int = 200) -> list[str]:
        t0 = time.perf_counter()
        rows = list(
            self.db.execute(
                select(SourceFile.relative_path)
                .where(SourceFile.snapshot_id == self.snapshot_id, SourceFile.is_excluded.is_(False))
                .order_by(SourceFile.relative_path.asc())
                .limit(min(limit, 500))
            ).scalars()
        )
        self._log("list_repository_files", {"limit": limit}, len(rows), len(rows) >= limit, t0)
        return rows

    def get_repository_overview(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        files = self.list_repository_files(limit=200)
        endpoints = self.list_api_endpoints(limit=50)
        symbols_count = len(
            list(
                self.db.execute(
                    select(CodeSymbol.id).where(CodeSymbol.snapshot_id == self.snapshot_id).limit(500)
                ).scalars()
            )
        )
        out = {
            "snapshot_id": str(self.snapshot_id),
            "eligible_files": files[:100],
            "total_eligible_files": len(files),
            "symbols_sampled": symbols_count,
            "api_endpoints": endpoints,
            "scanner_findings_count": len(self.scanner_findings),
        }
        self._log("get_repository_overview", {}, len(files), len(files) > 100, t0)
        return out

    def get_file_content(self, relative_path: str) -> str:
        t0 = time.perf_counter()
        if not self.snapshot_root:
            self._log("get_file_content", {"path": relative_path}, 0, False, t0, status="unavailable")
            return ""
        clean = relative_path.replace("\\", "/").lstrip("./")
        full = (self.snapshot_root / clean).resolve()
        try:
            full.relative_to(self.snapshot_root)
        except ValueError:
            self._log("get_file_content", {"path": relative_path}, 0, False, t0, status="blocked")
            return ""
        if not full.is_file():
            self._log("get_file_content", {"path": clean}, 0, False, t0, status="not_found")
            return ""
        raw = full.read_text(encoding="utf-8", errors="ignore")
        truncated = len(raw) > self.max_file_chars
        self._log("get_file_content", {"path": clean}, 1, truncated, t0)
        return raw[: self.max_file_chars]

    def get_source_range(self, relative_path: str, start_line: int, end_line: int) -> str:
        t0 = time.perf_counter()
        if not self.snapshot_root:
            self._log("get_source_range", {"path": relative_path}, 0, False, t0, status="unavailable")
            return ""
        clean = relative_path.replace("\\", "/").lstrip("./")
        full = (self.snapshot_root / clean).resolve()
        try:
            full.relative_to(self.snapshot_root)
        except ValueError:
            self._log("get_source_range", {"path": relative_path}, 0, False, t0, status="blocked")
            return ""
        if not full.is_file():
            self._log("get_source_range", {"path": clean}, 0, False, t0, status="not_found")
            return ""
        lines = full.read_text(encoding="utf-8", errors="ignore").splitlines()
        s = max(1, start_line)
        e = min(len(lines), max(s, end_line))
        numbered = [f"{i}: {lines[i - 1]}" for i in range(s, e + 1)]
        text = "\n".join(numbered)
        truncated = len(text) > self.max_file_chars
        self._log("get_source_range", {"path": clean, "start": s, "end": e}, len(numbered), truncated, t0)
        return text[: self.max_file_chars]

    def find_symbol(self, name: str, *, limit: int = 20) -> list[dict[str, Any]]:
        t0 = time.perf_counter()
        safe = name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = list(
            self.db.execute(
                select(CodeSymbol)
                .where(
                    CodeSymbol.snapshot_id == self.snapshot_id,
                    CodeSymbol.name.ilike(f"%{safe}%", escape="\\"),
                )
                .limit(min(limit, 50))
            ).scalars()
        )
        out = [
            {
                "name": r.name,
                "qualified_name": r.qualified_name,
                "symbol_type": r.symbol_type,
                "start_line": r.start_line,
                "end_line": r.end_line,
            }
            for r in rows
        ]
        self._log("find_symbol", {"name": name}, len(out), False, t0)
        return out

    def get_related_files(self, relative_path: str, *, max_depth: int = 2) -> list[dict[str, Any]]:
        t0 = time.perf_counter()
        rels = list(
            self.db.execute(select(CodeRelationship).where(CodeRelationship.snapshot_id == self.snapshot_id)).scalars()
        )
        if not rels:
            self._log("get_related_files", {"path": relative_path}, 0, False, t0)
            return []
        g = build_dependency_graph(rels)
        node = f"file:{relative_path.replace(chr(92), '/')}"
        out = bounded_bfs_neighbors(g, node, direction="outgoing", max_depth=max_depth, max_nodes=15)
        out += bounded_bfs_neighbors(g, node, direction="incoming", max_depth=max_depth, max_nodes=15)
        self._log("get_related_files", {"path": relative_path}, len(out), False, t0)
        return out[:20]

    def list_api_endpoints(self, *, limit: int = 50) -> list[dict[str, Any]]:
        t0 = time.perf_counter()
        rows = list(
            self.db.execute(
                select(ApiEndpoint).where(ApiEndpoint.snapshot_id == self.snapshot_id).limit(min(limit, 100))
            ).scalars()
        )
        out = [
            {
                "http_method": r.http_method,
                "route_pattern": r.route_pattern,
                "framework": r.framework,
                "relative_path": r.relative_path,
                "start_line": r.start_line,
            }
            for r in rows
        ]
        self._log("list_api_endpoints", {"limit": limit}, len(out), len(out) >= limit, t0)
        return out

    def semantic_search(self, query: str, *, top_k: int = 6) -> list[dict[str, Any]]:
        t0 = time.perf_counter()
        res = semantic_search(self.db, self.snapshot_id, query, top_k=top_k)
        self._log("semantic_search", {"query": query[:120], "top_k": top_k}, len(res), False, t0)
        return [{"relative_path": r.relative_path, "start_line": r.start_line, "end_line": r.end_line, "content": r.content} for r in res]

    def keyword_search(self, query: str, *, top_k: int = 6) -> list[dict[str, Any]]:
        t0 = time.perf_counter()
        res = keyword_search(self.db, self.snapshot_id, query, top_k=top_k)
        self._log("keyword_search", {"query": query[:120], "top_k": top_k}, len(res), False, t0)
        return [{"relative_path": r.relative_path, "start_line": r.start_line, "end_line": r.end_line, "content": r.content} for r in res]

    def retrieve_context(self, query: str, *, top_k: int = 6, token_budget: int = 2500) -> dict[str, Any]:
        t0 = time.perf_counter()
        ctx = assemble_context(
            self.db,
            self.snapshot_id,
            query,
            mode="hybrid",
            top_k=top_k,
            use_graph=True,
            token_budget=token_budget,
        )
        self._log("retrieve_context", {"query": query[:120]}, len(ctx["items"]), ctx["truncated"], t0)
        return ctx

    def get_scanner_findings(self, *, category: str | None = None) -> list[dict[str, Any]]:
        t0 = time.perf_counter()
        items = self.scanner_findings
        if category:
            items = [f for f in items if category.lower() in str(f.get("category") or "").lower()]
        self._log("get_scanner_findings", {"category": category}, len(items), False, t0)
        return items
