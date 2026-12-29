import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.ingestion.storage import LocalSnapshotStorage, SnapshotStorage
from app.intelligence.adapters.base import FileExtractionResult
from app.intelligence.adapters.java_adapter import JavaAdapter
from app.intelligence.adapters.js_ts_adapter import JsTsAdapter
from app.intelligence.parser_service import detect_grammar, parse_source_bytes
from app.intelligence.resolver import (
    build_symbol_lookup,
    resolve_java_import,
    resolve_js_import,
)
from app.models.ingestion import RepositorySnapshot
from app.models.intelligence import (
    ApiEndpoint,
    CodeRelationship,
    CodeSymbol,
    IntelligenceJob,
    ParsedFileRecord,
    ParsingDiagnostic,
)
from app.models.source_file import SourceFile
from app.workers.celery_app import celery_app

logger = logging.getLogger("accessguard.intelligence.worker")

_JAVA_ADAPTER = JavaAdapter()
_JS_TS_ADAPTER = JsTsAdapter()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _is_cancelled(db: Session, job_id: uuid.UUID) -> bool:
    db.expire_all()
    job = db.get(IntelligenceJob, job_id)
    return job is None or job.status in {"cancellation_requested", "cancelled"}


def execute_intelligence_job(
    job_id_str: str,
    *,
    db: Session | None = None,
    storage: SnapshotStorage | None = None,
) -> dict:
    """Parse snapshot files with Tree-sitter, extract symbols/endpoints, build relationships."""
    settings = get_settings()
    store = storage or LocalSnapshotStorage()
    own_session = db is None
    session = db or get_session_factory()()
    job_id = uuid.UUID(job_id_str)

    try:
        claim = session.execute(
            update(IntelligenceJob)
            .where(IntelligenceJob.id == job_id, IntelligenceJob.status == "queued")
            .values(status="running", started_at=_utc_now(), stage="loading_snapshot", error_code=None, error_message=None)
        )
        session.commit()
        if claim.rowcount != 1:
            current = session.get(IntelligenceJob, job_id)
            return {"status": current.status if current else "missing"}

        job = session.get(IntelligenceJob, job_id)
        if job is None:
            return {"status": "missing"}

        snapshot = session.get(RepositorySnapshot, job.snapshot_id)
        if snapshot is None:
            job.status = "failed"
            job.error_code = "snapshot_missing"
            job.error_message = "Repository snapshot no longer exists."
            job.completed_at = _utc_now()
            session.commit()
            return {"status": "failed"}

        # Clear previous intelligence output for this snapshot on clean re-index
        for model in (ParsingDiagnostic, ApiEndpoint, CodeRelationship, CodeSymbol, ParsedFileRecord):
            session.execute(delete(model).where(model.snapshot_id == snapshot.id))
        session.commit()

        files = list(
            session.execute(
                select(SourceFile)
                .where(SourceFile.snapshot_id == snapshot.id, SourceFile.is_excluded.is_(False))
                .order_by(SourceFile.relative_path.asc())
            )
            .scalars()
            .all()
        )
        all_paths = {f.relative_path for f in files}
        job.total_eligible_files = len(files)
        job.stage = "parsing_source_files"
        session.commit()

        extractions: dict[str, FileExtractionResult] = {}
        file_by_path: dict[str, SourceFile] = {f.relative_path: f for f in files}
        symbol_id_by_local: dict[tuple[str, str], uuid.UUID] = {}
        symbol_id_by_name: dict[str, list[uuid.UUID]] = {}
        has_partial_errors = False
        total_symbols = 0

        for idx, sf in enumerate(files, start=1):
            if idx % 10 == 0 and _is_cancelled(session, job_id):
                j_cancel = session.get(IntelligenceJob, job_id)
                if j_cancel:
                    j_cancel.status = "cancelled"
                    j_cancel.completed_at = _utc_now()
                    session.commit()
                return {"status": "cancelled"}

            if sf.is_binary or sf.is_sensitive:
                session.add(
                    ParsedFileRecord(
                        snapshot_id=snapshot.id,
                        source_file_id=sf.id,
                        language=sf.language,
                        parser_version=settings.intelligence_parser_version,
                        parse_status="skipped",
                    )
                )
                continue

            grammar = detect_grammar(sf.relative_path)
            if grammar is None:
                session.add(
                    ParsedFileRecord(
                        snapshot_id=snapshot.id,
                        source_file_id=sf.id,
                        language=sf.language,
                        parser_version=settings.intelligence_parser_version,
                        parse_status="unsupported",
                    )
                )
                continue

            if sf.size_bytes > settings.max_parsed_file_bytes:
                session.add(
                    ParsedFileRecord(
                        snapshot_id=snapshot.id,
                        source_file_id=sf.id,
                        language=sf.language,
                        parser_version=settings.intelligence_parser_version,
                        parse_status="skipped",
                    )
                )
                session.add(
                    ParsingDiagnostic(
                        snapshot_id=snapshot.id,
                        source_file_id=sf.id,
                        diagnostic_type="skipped",
                        relative_path=sf.relative_path,
                        start_line=1,
                        end_line=1,
                        start_col=0,
                        message=f"File skipped: exceeds {settings.max_parsed_file_bytes} byte parsing limit.",
                    )
                )
                continue

            try:
                disk_path = store.resolve_snapshot_file(snapshot.storage_ref, sf.relative_path)
                raw_bytes = disk_path.read_bytes() if disk_path.is_file() else b""
            except Exception:
                has_partial_errors = True
                session.add(
                    ParsedFileRecord(
                        snapshot_id=snapshot.id,
                        source_file_id=sf.id,
                        language=sf.language,
                        parser_version=settings.intelligence_parser_version,
                        parse_status="failed",
                    )
                )
                continue

            parsed = parse_source_bytes(sf.relative_path, raw_bytes, max_file_bytes=settings.max_parsed_file_bytes)
            if parsed.status in ("parsed_with_errors", "failed"):
                has_partial_errors = True

            for d in parsed.diagnostics:
                session.add(
                    ParsingDiagnostic(
                        snapshot_id=snapshot.id,
                        source_file_id=sf.id,
                        diagnostic_type=d.diagnostic_type,
                        relative_path=sf.relative_path,
                        start_line=d.start_line,
                        end_line=d.end_line,
                        start_col=d.start_col,
                        message=d.message,
                    )
                )

            sym_count = 0
            if parsed.tree is not None and parsed.status in ("parsed", "parsed_with_errors"):
                adapter = _JAVA_ADAPTER if grammar == "java" else _JS_TS_ADAPTER
                ext = adapter.extract(sf.relative_path, parsed.tree, parsed.source_bytes)
                extractions[sf.relative_path] = ext

                # Persist symbols (parents first since adapters append parents before children)
                for s in ext.symbols:
                    if total_symbols >= settings.max_symbols_per_snapshot:
                        has_partial_errors = True
                        break
                    sid = uuid.uuid4()
                    parent_sid = symbol_id_by_local.get((sf.relative_path, s.parent_local_key)) if s.parent_local_key else None
                    symbol_id_by_local[(sf.relative_path, s.local_key)] = sid
                    symbol_id_by_name.setdefault(s.name, []).append(sid)
                    session.add(
                        CodeSymbol(
                            id=sid,
                            project_id=snapshot.project_id,
                            snapshot_id=snapshot.id,
                            source_file_id=sf.id,
                            relative_path=sf.relative_path,
                            name=s.name[:255],
                            qualified_name=s.qualified_name[:512],
                            symbol_type=s.symbol_type,
                            parent_symbol_id=parent_sid,
                            visibility=s.visibility,
                            modifiers=s.modifiers,
                            parameters=s.parameters,
                            return_type=(s.return_type[:255] if s.return_type else None),
                            signature=s.signature,
                            doc_summary=s.doc_summary,
                            start_line=s.start_line,
                            end_line=s.end_line,
                            start_col=s.start_col,
                            end_col=s.end_col,
                            start_byte=s.start_byte,
                            end_byte=s.end_byte,
                        )
                    )
                    sym_count += 1
                    total_symbols += 1

            session.add(
                ParsedFileRecord(
                    snapshot_id=snapshot.id,
                    source_file_id=sf.id,
                    language=sf.language,
                    parser_version=settings.intelligence_parser_version,
                    parse_status=parsed.status,
                    syntax_error_count=parsed.syntax_error_count,
                    symbol_count=sym_count,
                    duration_ms=parsed.duration_ms,
                )
            )
            if idx % 20 == 0 or idx == len(files):
                job.processed_files = idx
                session.commit()

        session.flush()

        # Pass 2: cross-file import resolution, calls, inheritance, endpoints, relationships
        if _is_cancelled(session, job_id):
            j_cancel = session.get(IntelligenceJob, job_id)
            if j_cancel:
                j_cancel.status = "cancelled"
                j_cancel.completed_at = _utc_now()
                session.commit()
            return {"status": "cancelled"}

        job = session.get(IntelligenceJob, job_id)
        if job is None:
            return {"status": "missing"}
        job.stage = "resolving_relationships"
        session.commit()

        class_to_path, _ = build_symbol_lookup(extractions)
        package_to_paths: dict[str, list[str]] = {}
        for rel, ext in extractions.items():
            if ext.package_name:
                package_to_paths.setdefault(ext.package_name, []).append(rel)

        seen_edges: set[tuple[str, str, str]] = set()
        edge_count = 0

        def _add_edge(
            src_id: str,
            src_type: str,
            src_label: str,
            tgt_id: str | None,
            tgt_type: str,
            tgt_label: str,
            rel_type: str,
            res_status: str,
            rel_path: str,
            start_line: int,
            end_line: int,
            evidence: str,
        ) -> None:
            nonlocal edge_count
            if edge_count >= settings.max_graph_edges:
                return
            key = (src_id, tgt_id or tgt_label, rel_type)
            if key in seen_edges:
                return
            seen_edges.add(key)
            session.add(
                CodeRelationship(
                    snapshot_id=snapshot.id,
                    source_node_id=src_id,
                    source_node_type=src_type,
                    source_label=src_label[:512],
                    target_node_id=tgt_id,
                    target_node_type=tgt_type,
                    target_label=tgt_label[:512],
                    relationship_type=rel_type,
                    resolution_status=res_status,
                    relative_path=rel_path,
                    start_line=start_line,
                    end_line=end_line,
                    evidence=evidence,
                )
            )
            edge_count += 1

        for rel, ext in extractions.items():
            sf = file_by_path[rel]
            file_node_id = f"file:{rel}"
            is_java = rel.endswith(".java")

            # Imports
            for imp in ext.imports:
                if is_java:
                    target_path, rstatus = resolve_java_import(imp.raw_target, class_to_path, package_to_paths)
                else:
                    target_path, rstatus = resolve_js_import(imp.raw_target, rel, all_paths)
                _add_edge(
                    file_node_id, "file", rel,
                    f"file:{target_path}" if target_path else None,
                    "file" if target_path else "external",
                    target_path or imp.raw_target,
                    "IMPORTS", rstatus, rel, imp.start_line, imp.end_line,
                    f"import {imp.raw_target}",
                )

            # Inheritance
            for inh in ext.inheritances:
                src_sid = symbol_id_by_local.get((rel, inh.source_local_key))
                target_path = class_to_path.get(inh.target_name)
                _add_edge(
                    f"symbol:{src_sid}" if src_sid else file_node_id,
                    "class" if src_sid else "file",
                    inh.source_local_key.split(":")[1] if ":" in inh.source_local_key else inh.source_local_key,
                    f"file:{target_path}" if target_path else None,
                    "class", inh.target_name, inh.relationship_type,
                    "resolved" if target_path else "unresolved",
                    rel, inh.start_line, inh.end_line,
                    f"{inh.relationship_type} {inh.target_name}",
                )

            # Calls (conservative symbol lookup)
            for call in ext.calls:
                caller_sid = symbol_id_by_local.get((rel, call.caller_local_key)) if call.caller_local_key else None
                candidates = symbol_id_by_name.get(call.called_name, [])
                if len(candidates) == 1:
                    tgt_id, rstatus = f"symbol:{candidates[0]}", "resolved"
                elif len(candidates) > 1:
                    tgt_id, rstatus = None, "ambiguous"
                else:
                    tgt_id, rstatus = None, "unresolved"
                _add_edge(
                    f"symbol:{caller_sid}" if caller_sid else file_node_id,
                    "method" if caller_sid else "file",
                    call.caller_local_key.split(":")[1] if (call.caller_local_key and ":" in call.caller_local_key) else rel,
                    tgt_id, "method", call.called_name, "CALLS", rstatus,
                    rel, call.start_line, call.end_line,
                    f"Call {call.receiver + '.' if call.receiver else ''}{call.called_name}({call.arg_count} args)",
                )

            # Spring DI injections
            for cls_key, dep_type, line in ext.injections:
                cls_sid = symbol_id_by_local.get((rel, cls_key))
                dep_path = class_to_path.get(dep_type)
                _add_edge(
                    f"symbol:{cls_sid}" if cls_sid else file_node_id,
                    "class", cls_key.split(":")[1] if ":" in cls_key else rel,
                    f"file:{dep_path}" if dep_path else None,
                    "class", dep_type, "INJECTS",
                    "resolved" if dep_path else "unresolved",
                    rel, line, line, f"Dependency injection of {dep_type}",
                )

            # React JSX usages
            for usage in ext.jsx_usages:
                parent_sid = symbol_id_by_local.get((rel, usage.parent_local_key)) if usage.parent_local_key else None
                candidates = symbol_id_by_name.get(usage.component_name, [])
                _add_edge(
                    f"symbol:{parent_sid}" if parent_sid else file_node_id,
                    "react_component" if parent_sid else "file",
                    usage.parent_local_key.split(":")[1] if (usage.parent_local_key and ":" in usage.parent_local_key) else rel,
                    f"symbol:{candidates[0]}" if len(candidates) == 1 else None,
                    "react_component", usage.component_name, "USES_COMPONENT",
                    "resolved" if len(candidates) == 1 else ("ambiguous" if len(candidates) > 1 else "unresolved"),
                    rel, usage.start_line, usage.end_line, f"JSX <{usage.component_name} />",
                )

            # API Endpoints
            for ep in ext.endpoints:
                handler_sid = symbol_id_by_local.get((rel, ep.handler_local_key)) if ep.handler_local_key else None
                if handler_sid is None and ep.handler_name:
                    same_file_matches = [
                        symbol_id_by_local[(rel, s.local_key)]
                        for s in ext.symbols
                        if s.name == ep.handler_name and (rel, s.local_key) in symbol_id_by_local
                    ]
                    if len(same_file_matches) == 1:
                        handler_sid = same_file_matches[0]
                related_calls = [
                    c.called_name for c in ext.calls if ep.start_line <= c.start_line <= ep.end_line
                ][:20]
                ep_obj = ApiEndpoint(
                    snapshot_id=snapshot.id,
                    source_file_id=sf.id,
                    http_method=ep.http_method,
                    route_pattern=ep.route_pattern,
                    framework=ep.framework,
                    handler_symbol_id=handler_sid,
                    handler_name=ep.handler_name,
                    controller_name=ep.controller_name,
                    middleware_refs=ep.middleware_refs,
                    related_calls=related_calls,
                    relative_path=rel,
                    start_line=ep.start_line,
                    end_line=ep.end_line,
                    resolution_status=ep.resolution_status,
                    evidence=ep.evidence,
                )
                session.add(ep_obj)
                session.flush()
                _add_edge(
                    f"endpoint:{ep_obj.id}", "endpoint", f"{ep.http_method} {ep.route_pattern}",
                    f"symbol:{handler_sid}" if handler_sid else file_node_id,
                    "method" if handler_sid else "file",
                    ep.handler_name or rel, "HANDLES_ROUTE",
                    "resolved" if handler_sid else "ambiguous",
                    rel, ep.start_line, ep.end_line, ep.evidence,
                )

        job.status = "partial" if has_partial_errors else "completed"
        job.stage = "completed"
        job.processed_files = len(files)
        job.completed_at = _utc_now()
        session.commit()

        logger.info("Intelligence job %s finished (%s): symbols=%d edges=%d", job_id, job.status, total_symbols, edge_count)
        return {"status": job.status, "symbols": total_symbols, "edges": edge_count}

    except Exception:
        session.rollback()
        job = session.get(IntelligenceJob, job_id)
        if job:
            job.status = "failed"
            job.error_code = "intelligence_failed"
            job.error_message = "An unexpected error occurred during repository intelligence processing."
            job.completed_at = _utc_now()
            session.commit()
        logger.exception("Intelligence job %s failed unexpectedly", job_id)
        return {"status": "failed"}

    finally:
        if own_session:
            session.close()


@celery_app.task(
    bind=True,
    name="accessguard.run_intelligence_job",
    soft_time_limit=180,
    time_limit=210,
)
def run_intelligence_job_task(self, job_id_str: str) -> dict:
    return execute_intelligence_job(job_id_str)
