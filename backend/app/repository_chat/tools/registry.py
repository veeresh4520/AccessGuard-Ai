"""Typed, read-only, snapshot-scoped tool registry for Phase 12 Repository AI Chat."""

from __future__ import annotations

import time
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.architecture.algorithms.graph_ops import compute_change_impact
from app.architecture.graphs.builder import build_multidigraph_from_records
from app.architecture.schemas.architecture import ArchitectureEdgeSchema, ArchitectureNodeSchema
from app.models.architecture import ArchitectureAnalysis
from app.models.audit import Finding
from app.models.frontend_audit import FrontendAudit, FrontendAuditFinding
from app.models.intelligence import ApiEndpoint, CodeSymbol
from app.models.patch import Patch
from app.models.source_file import SourceFile
from app.models.verification import VerificationJob
from app.repository_chat.schemas.chat import ChatCitationSchema, ChatToolTraceSchema
from app.retrieval.context_assembler import assemble_context

READ_ONLY_TOOL_NAMES = frozenset(
    {
        "get_repository_overview",
        "search_code",
        "find_symbol",
        "get_api_endpoints",
        "get_architecture_summary",
        "get_dependency_cycles",
        "analyze_change_impact",
        "search_findings",
        "get_patch_details",
        "get_verification_result",
        "get_frontend_audit_result",
    }
)


class ChatToolkit:
    """Read-only tools strictly bound to a single authorized (project_id, snapshot_id)."""

    def __init__(self, db: Session, project_id: uuid.UUID, snapshot_id: uuid.UUID, user_id: uuid.UUID) -> None:
        self.db = db
        self.project_id = project_id
        self.snapshot_id = snapshot_id
        self.user_id = user_id
        self.traces: list[ChatToolTraceSchema] = []
        self.citations: list[ChatCitationSchema] = []
        self._cite_seq = 0

    def _next_cite_id(self) -> str:
        self._cite_seq += 1
        return f"cite-{self._cite_seq}"

    def execute_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        args = arguments or {}
        if name not in READ_ONLY_TOOL_NAMES:
            self.traces.append(
                ChatToolTraceSchema(
                    tool_name=name,
                    arguments=args,
                    status="blocked",
                    summary="Tool rejected: not in read-only allowlist.",
                )
            )
            return {"error": f"Tool '{name}' is not permitted in read-only chat mode."}

        t0 = time.perf_counter()
        try:
            handler = getattr(self, f"_tool_{name}")
            out = handler(args)
            dur = round((time.perf_counter() - t0) * 1000, 2)
            count = int(out.get("count", 0))
            self.traces.append(
                ChatToolTraceSchema(
                    tool_name=name,
                    arguments=args,
                    result_count=count,
                    status="ok" if count > 0 else "empty",
                    duration_ms=dur,
                    summary=str(out.get("summary", "")),
                )
            )
            return out
        except Exception as exc:
            dur = round((time.perf_counter() - t0) * 1000, 2)
            self.traces.append(
                ChatToolTraceSchema(
                    tool_name=name,
                    arguments=args,
                    status="error",
                    duration_ms=dur,
                    summary=f"Tool failed: {type(exc).__name__}",
                )
            )
            return {"error": f"Tool execution error: {type(exc).__name__}", "count": 0}

    def _tool_get_repository_overview(self, _args: dict[str, Any]) -> dict[str, Any]:
        files = list(
            self.db.execute(
                select(SourceFile.relative_path, SourceFile.language)
                .where(SourceFile.snapshot_id == self.snapshot_id, SourceFile.is_excluded.is_(False))
                .limit(200)
            ).all()
        )
        langs: dict[str, int] = {}
        for _, lang in files:
            key = lang or "Unknown"
            langs[key] = langs.get(key, 0) + 1
        return {
            "count": len(files),
            "languages": langs,
            "sample_files": [p for p, _ in files[:15]],
            "summary": f"{len(files)} eligible files across {len(langs)} language(s).",
        }

    def _tool_search_code(self, args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query") or "")[:300]
        if not query.strip():
            return {"count": 0, "items": [], "summary": "Empty search query."}
        ctx = assemble_context(self.db, self.snapshot_id, query, mode="hybrid", top_k=5, use_graph=True, token_budget=2500)
        items = ctx.get("items") or []
        for it in items:
            self.citations.append(
                ChatCitationSchema(
                    citation_id=self._next_cite_id(),
                    snapshot_id=str(self.snapshot_id),
                    evidence_type="source_chunk",
                    relative_path=it.get("relative_path"),
                    start_line=it.get("start_line"),
                    end_line=it.get("end_line"),
                    symbol_name=it.get("qualified_symbol_name"),
                    excerpt=str(it.get("content") or "")[:400],
                )
            )
        return {"count": len(items), "items": items, "summary": f"Retrieved {len(items)} hybrid RAG chunk(s)."}

    def _tool_find_symbol(self, args: dict[str, Any]) -> dict[str, Any]:
        term = str(args.get("query") or "").strip()
        stmt = select(CodeSymbol).where(CodeSymbol.snapshot_id == self.snapshot_id)
        if term:
            escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            stmt = stmt.where(
                CodeSymbol.name.ilike(pattern, escape="\\")
                | CodeSymbol.qualified_name.ilike(pattern, escape="\\")
            )
        matched = list(self.db.execute(stmt.limit(10)).scalars())
        for s in matched:
            self.citations.append(
                ChatCitationSchema(
                    citation_id=self._next_cite_id(),
                    snapshot_id=str(self.snapshot_id),
                    evidence_type="symbol",
                    relative_path=s.relative_path,
                    start_line=s.start_line,
                    end_line=s.end_line,
                    symbol_name=s.qualified_name or s.name,
                    excerpt=s.signature or s.name,
                )
            )
        return {
            "count": len(matched),
            "symbols": [
                {"name": s.name, "qualified_name": s.qualified_name, "path": s.relative_path, "start_line": s.start_line}
                for s in matched
            ],
            "summary": f"Found {len(matched)} matching symbol(s).",
        }

    def _tool_get_api_endpoints(self, _args: dict[str, Any]) -> dict[str, Any]:
        rows = list(
            self.db.execute(
                select(ApiEndpoint).where(ApiEndpoint.snapshot_id == self.snapshot_id).limit(25)
            ).scalars()
        )
        for ep in rows[:5]:
            self.citations.append(
                ChatCitationSchema(
                    citation_id=self._next_cite_id(),
                    snapshot_id=str(self.snapshot_id),
                    evidence_type="architecture",
                    relative_path=ep.relative_path,
                    start_line=ep.start_line,
                    end_line=ep.end_line,
                    symbol_name=ep.handler_name,
                    excerpt=f"{ep.http_method} {ep.route_pattern}",
                )
            )
        return {
            "count": len(rows),
            "endpoints": [
                {"method": r.http_method, "route": r.route_pattern, "framework": r.framework, "path": r.relative_path}
                for r in rows
            ],
            "summary": f"Found {len(rows)} API endpoint(s).",
        }

    def _latest_arch(self) -> ArchitectureAnalysis | None:
        return (
            self.db.execute(
                select(ArchitectureAnalysis)
                .where(
                    ArchitectureAnalysis.snapshot_id == self.snapshot_id,
                    ArchitectureAnalysis.user_id == self.user_id,
                )
                .order_by(ArchitectureAnalysis.created_at.desc())
                .limit(1)
            )
            .scalars()
            .first()
        )

    def _tool_get_architecture_summary(self, _args: dict[str, Any]) -> dict[str, Any]:
        a = self._latest_arch()
        if a is None:
            return {"count": 0, "summary": "No architecture analysis found for this snapshot yet."}
        return {
            "count": 1,
            "node_count": a.node_count,
            "edge_count": a.edge_count,
            "cycle_count": a.cycle_count,
            "scc_count": a.scc_count,
            "violation_count": a.violation_count,
            "summary": (
                f"Architecture has {a.node_count} nodes, {a.edge_count} edges, "
                f"{a.cycle_count} cycle group(s), and {a.violation_count} rule violation(s)."
            ),
        }

    def _tool_get_dependency_cycles(self, _args: dict[str, Any]) -> dict[str, Any]:
        a = self._latest_arch()
        if a is None:
            return {"count": 0, "cycles": [], "summary": "No architecture analysis found."}
        return {
            "count": len(a.cycles_json),
            "cycles": a.cycles_json[:10],
            "summary": f"Found {len(a.cycles_json)} cyclic dependency group(s).",
        }

    def _tool_analyze_change_impact(self, args: dict[str, Any]) -> dict[str, Any]:
        a = self._latest_arch()
        if a is None:
            return {"count": 0, "summary": "No architecture analysis found for change impact traversal."}
        target = str(args.get("query") or "")
        match = next(
            (n["node_id"] for n in a.nodes_json if target and target.lower() in n["node_id"].lower()),
            None,
        )
        if not match:
            return {"count": 0, "summary": "No matching architecture node found for impact query."}
        nodes = [ArchitectureNodeSchema(**n) for n in a.nodes_json]
        edges = [ArchitectureEdgeSchema(**e) for e in a.edges_json]
        g = build_multidigraph_from_records(nodes, edges)
        imp = compute_change_impact(g, match, max_depth=3)
        return {
            "count": len(imp.direct_dependents) + len(imp.indirect_dependents),
            "impact": imp.model_dump(),
            "summary": f"{match}: {len(imp.direct_dependents)} direct, {len(imp.indirect_dependents)} indirect dependent(s).",
        }

    def _tool_search_findings(self, _args: dict[str, Any]) -> dict[str, Any]:
        rows = list(
            self.db.execute(
                select(Finding)
                .where(Finding.snapshot_id == self.snapshot_id, Finding.project_id == self.project_id)
                .limit(15)
            ).scalars()
        )
        for f in rows[:6]:
            self.citations.append(
                ChatCitationSchema(
                    citation_id=self._next_cite_id(),
                    snapshot_id=str(self.snapshot_id),
                    evidence_type="finding",
                    relative_path=f.relative_path,
                    start_line=f.start_line,
                    end_line=f.end_line,
                    excerpt=f.title,
                )
            )
        return {
            "count": len(rows),
            "findings": [{"id": str(f.id), "severity": f.severity, "title": f.title, "path": f.relative_path} for f in rows],
            "summary": f"Found {len(rows)} audit finding(s) on this snapshot.",
        }

    def _tool_get_patch_details(self, _args: dict[str, Any]) -> dict[str, Any]:
        rows = list(
            self.db.execute(
                select(Patch).where(Patch.snapshot_id == self.snapshot_id, Patch.project_id == self.project_id).limit(10)
            ).scalars()
        )
        return {
            "count": len(rows),
            "patches": [{"id": str(p.id), "status": p.status, "summary": p.summary} for p in rows],
            "summary": f"Found {len(rows)} generated patch(es).",
        }

    def _tool_get_verification_result(self, _args: dict[str, Any]) -> dict[str, Any]:
        rows = list(
            self.db.execute(
                select(VerificationJob)
                .where(VerificationJob.snapshot_id == self.snapshot_id, VerificationJob.user_id == self.user_id)
                .limit(10)
            ).scalars()
        )
        return {
            "count": len(rows),
            "verifications": [{"id": str(v.id), "verdict": v.verdict, "mode": v.execution_mode} for v in rows],
            "summary": f"Found {len(rows)} verification record(s).",
        }

    def _tool_get_frontend_audit_result(self, _args: dict[str, Any]) -> dict[str, Any]:
        audits = list(
            self.db.execute(
                select(FrontendAudit)
                .where(FrontendAudit.snapshot_id == self.snapshot_id, FrontendAudit.user_id == self.user_id)
                .limit(5)
            ).scalars()
        )
        if not audits:
            return {"count": 0, "summary": "No frontend audits recorded for this snapshot."}
        cnt = self.db.execute(
            select(func.count(FrontendAuditFinding.id)).where(FrontendAuditFinding.frontend_audit_id == audits[0].id)
        ).scalar_one()
        return {
            "count": int(cnt),
            "summary": f"Latest frontend audit status={audits[0].status} with {cnt} finding(s).",
        }
