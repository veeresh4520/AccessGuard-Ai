"""LangGraph workflow for Phase 7 AI-powered, deterministically validated patch generation."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.base import LLMMessage, LLMProvider
from app.llm.exceptions import LLMError
from app.models.audit import Finding
from app.models.source_file import SourceFile
from app.patches.diff_engine import check_patch_with_git_apply, generate_unified_diff
from app.patches.impact import analyze_file_impact
from app.patches.schemas import PatchCriticResult, RepairPlan, StructuredEdit
from app.patches.syntax_check import compare_syntax_errors
from app.patches.validator import norm_rel_path, validate_and_apply_edits
from app.prompts.registry import get_prompt
from app.retrieval.context_assembler import assemble_context


class PatchGraphState(TypedDict, total=False):
    finding_id: str
    snapshot_id: str
    revision: int
    max_revisions: int
    context_text: str
    primary_file: str
    primary_file_hash: str
    primary_file_lines: list[str]
    impact: dict[str, Any]
    plan: dict[str, Any]
    raw_edits: list[dict[str, Any]]
    validation_valid: bool
    validation_errors: list[str]
    edit_results: list[dict[str, Any]]
    changed_files_meta: list[dict[str, Any]]
    unified_diff: str
    lines_added: int
    lines_removed: int
    git_apply_status: str
    git_apply_message: str
    critic: dict[str, Any]
    suggested_tests: list[str]
    status: str  # ready_for_review | validation_failed | critic_rejected | insufficient_context
    total_tokens: int
    cancelled: bool


def _deterministic_fallback_edit(finding: Finding, file_hash: str, lines: list[str]) -> list[dict[str, Any]]:
    """When LLM is disabled, turn a finding's existing `suggested_code` into a validated edit if exact."""
    if not (finding.suggested_code or "").strip():
        return []
    s = max(1, finding.start_line)
    e = min(len(lines), max(s, finding.end_line))
    actual_slice = "\n".join(lines[s - 1 : e])
    return [
        {
            "edit_id": f"fallback-{finding.id.hex[:8]}",
            "file_path": norm_rel_path(finding.relative_path),
            "expected_file_hash": file_hash,
            "start_line": s,
            "end_line": e,
            "expected_original_text": actual_slice,
            "replacement_text": finding.suggested_code,
            "change_reason": finding.suggested_fix or "Suggested fix carried from audit finding.",
        }
    ]


def build_patch_graph(
    *,
    db: Session,
    finding: Finding,
    snapshot_root: Path,
    provider: LLMProvider | None,
    max_revisions: int = 2,
    is_cancelled=lambda: False,
):
    indexed_rows = list(
        db.execute(select(SourceFile).where(SourceFile.snapshot_id == finding.snapshot_id)).scalars()
    )
    indexed_files = {
        norm_rel_path(sf.relative_path): {
            "is_sensitive": sf.is_sensitive,
            "is_binary": sf.is_binary,
            "sha256_hash": sf.sha256_hash,
        }
        for sf in indexed_rows
    }

    def node_retrieve_context(state: PatchGraphState) -> dict[str, Any]:
        if is_cancelled():
            return {"cancelled": True}
        norm = norm_rel_path(finding.relative_path)
        meta = indexed_files.get(norm)
        if not meta or meta.get("is_sensitive") or meta.get("is_binary"):
            return {"status": "insufficient_context", "context_text": "", "primary_file": norm}

        full = (snapshot_root / norm).resolve()
        try:
            full.relative_to(snapshot_root.resolve())
            raw_bytes = full.read_bytes()
            text = raw_bytes.decode("utf-8", errors="ignore")
        except (ValueError, OSError):
            return {"status": "insufficient_context", "context_text": "", "primary_file": norm}

        file_hash = hashlib.sha256(raw_bytes).hexdigest()
        lines = text.splitlines()
        # Center a 200-line window around the finding so lines > 200 are always visible
        win_start = max(1, finding.start_line - 80)
        win_end = min(len(lines), max(finding.end_line + 80, win_start + 199))
        if win_end - win_start > 200:
            win_end = min(len(lines), win_start + 200)
        numbered = "\n".join(f"{ln_no}: {lines[ln_no - 1]}" for ln_no in range(win_start, win_end + 1))

        # Supplement with Phase 4 hybrid RAG context, strictly excluding sensitive/binary/unindexed files
        rag_note = ""
        try:
            ctx = assemble_context(
                db,
                finding.snapshot_id,
                f"{finding.title} {finding.relative_path}",
                mode="hybrid",
                top_k=4,
                use_graph=True,
                token_budget=1800,
            )
            extra = []
            for it in ctx.get("items", []):
                rel_it = norm_rel_path(it["relative_path"])
                if rel_it == norm:
                    continue
                it_meta = indexed_files.get(rel_it)
                if not it_meta or it_meta.get("is_sensitive") or it_meta.get("is_binary"):
                    continue
                extra.append(
                    f"<untrusted_source path=\"{rel_it}\" lines=\"{it['start_line']}-{it['end_line']}\">\n{it['content'][:500]}\n</untrusted_source>"
                )
                if len(extra) >= 3:
                    break
            rag_note = "\n\n".join(extra)
        except Exception:
            rag_note = ""

        ctx_text = (
            f"<untrusted_source path=\"{norm}\" sha256=\"{file_hash}\">\n{numbered}\n</untrusted_source>"
            + (f"\n\nRelated context:\n{rag_note}" if rag_note else "")
        )
        return {
            "primary_file": norm,
            "primary_file_hash": file_hash,
            "primary_file_lines": lines,
            "context_text": ctx_text,
            "revision": 0,
            "max_revisions": max_revisions,
            "total_tokens": 0,
            "cancelled": False,
        }

    def node_analyze_impact(state: PatchGraphState) -> dict[str, Any]:
        if state.get("cancelled") or state.get("status") == "insufficient_context":
            return {}
        imp = analyze_file_impact(db, finding.snapshot_id, state.get("primary_file") or finding.relative_path)
        return {"impact": imp}

    def node_plan_repair(state: PatchGraphState) -> dict[str, Any]:
        if state.get("cancelled") or is_cancelled() or state.get("status") == "insufficient_context":
            return {"cancelled": True} if is_cancelled() else {}
        tokens = int(state.get("total_tokens") or 0)
        if provider is None:
            plan = RepairPlan(
                root_cause=finding.root_cause or finding.title,
                repair_strategy=finding.suggested_fix or "Apply targeted fix from existing finding suggestion.",
                affected_files=[state.get("primary_file") or finding.relative_path],
                suggested_tests=list(finding.suggested_tests or []),
                insufficient_context=not bool((finding.suggested_code or "").strip()),
                uncertainty="LLM disabled; using deterministic fallback from finding suggestion.",
            )
            return {
                "plan": plan.model_dump(),
                "status": "insufficient_context" if plan.insufficient_context else state.get("status", "draft"),
                "total_tokens": tokens,
            }

        prompt = get_prompt("patch_planner")
        user_msg = (
            f"Finding: {finding.title} ({finding.severity}, {finding.category})\n"
            f"Location: {finding.relative_path}:{finding.start_line}-{finding.end_line}\n"
            f"Root cause: {finding.root_cause}\n"
            f"Context:\n{state.get('context_text', '')[:6000]}"
        )
        try:
            resp = provider.generate_structured(
                [LLMMessage(role="system", content=prompt.system_prompt), LLMMessage(role="user", content=user_msg)],
                max_tokens=800,
                temperature=0.0,
            )
            tokens += resp.usage.total_tokens
            plan = RepairPlan(**(resp.parsed_json or {}))
        except (LLMError, Exception) as exc:
            plan = RepairPlan(
                root_cause=finding.root_cause or finding.title,
                repair_strategy=f"Planner fallback ({type(exc).__name__})",
                affected_files=[state.get("primary_file") or finding.relative_path],
                insufficient_context=True,
                uncertainty=str(exc)[:300],
            )
        return {
            "plan": plan.model_dump(),
            "status": "insufficient_context" if plan.insufficient_context else "draft",
            "total_tokens": tokens,
        }

    def node_generate_edits(state: PatchGraphState) -> dict[str, Any]:
        if state.get("cancelled") or is_cancelled() or state.get("status") == "insufficient_context":
            return {"cancelled": True} if is_cancelled() else {}
        tokens = int(state.get("total_tokens") or 0)
        rev = int(state.get("revision") or 0)
        if provider is None:
            edits = _deterministic_fallback_edit(
                finding,
                state.get("primary_file_hash") or "",
                state.get("primary_file_lines") or [],
            )
            return {
                "raw_edits": edits,
                "suggested_tests": list(finding.suggested_tests or []),
                "revision": rev + 1,
                "total_tokens": tokens,
            }

        prompt = get_prompt("patch_generator")
        feedback = ""
        if state.get("validation_errors"):
            feedback = "\nPrevious validation errors to fix:\n- " + "\n- ".join(state["validation_errors"])
        elif (state.get("critic") or {}).get("decision") == "revision_required":
            feedback = f"\nCritic feedback: {(state.get('critic') or {}).get('rationale', '')}"

        user_msg = (
            f"Repair plan: {state.get('plan')}\n"
            f"Primary file hash: {state.get('primary_file_hash')}\n"
            f"{feedback}\n\n"
            f"Source:\n{state.get('context_text', '')[:6000]}"
        )
        try:
            resp = provider.generate_structured(
                [LLMMessage(role="system", content=prompt.system_prompt), LLMMessage(role="user", content=user_msg)],
                max_tokens=1400,
                temperature=0.0,
            )
            tokens += resp.usage.total_tokens
            parsed = resp.parsed_json or {}
            if parsed.get("insufficient_context"):
                return {"raw_edits": [], "status": "insufficient_context", "revision": rev + 1, "total_tokens": tokens}
            raw_edits = parsed.get("edits") if isinstance(parsed.get("edits"), list) else []
            tests = [str(t)[:240] for t in (parsed.get("suggested_tests") or [])[:8]]
            return {"raw_edits": raw_edits, "suggested_tests": tests, "revision": rev + 1, "total_tokens": tokens}
        except LLMError as exc:
            return {
                "raw_edits": [],
                "validation_errors": [f"LLM generation error: {exc}"],
                "status": "validation_failed",
                "revision": rev + 1,
                "total_tokens": tokens,
            }

    def node_validate_and_diff(state: PatchGraphState) -> dict[str, Any]:
        if state.get("cancelled") or state.get("status") == "insufficient_context":
            return {}
        parsed_edits: list[StructuredEdit] = []
        parse_errors: list[str] = []
        for idx, raw in enumerate(state.get("raw_edits") or []):
            try:
                se = StructuredEdit(**raw)
                if not se.edit_id:
                    se.edit_id = f"edit-{idx + 1}"
                parsed_edits.append(se)
            except Exception as exc:
                parse_errors.append(f"Edit #{idx + 1} schema error: {type(exc).__name__}")

        if parse_errors or not parsed_edits:
            return {
                "validation_valid": False,
                "validation_errors": parse_errors or ["No valid structured edits produced."],
                "edit_results": [],
                "status": "validation_failed",
            }

        outcome = validate_and_apply_edits(
            edits=parsed_edits,
            snapshot_root=snapshot_root,
            indexed_files=indexed_files,
        )
        edit_res_dicts = [
            {**er.edit.model_dump(), "validation_status": "valid" if er.valid else "invalid", "validation_reason": er.reason}
            for er in outcome.edit_results
        ]
        if not outcome.valid:
            return {
                "validation_valid": False,
                "validation_errors": outcome.errors,
                "edit_results": edit_res_dicts,
                "status": "validation_failed",
            }

        diff_res = generate_unified_diff(outcome.candidate_files)
        git_status, git_msg = check_patch_with_git_apply(outcome.candidate_files, diff_res.unified_diff)

        changed_meta: list[dict[str, Any]] = []
        syntax_regressed = False
        for rel, cf in sorted(outcome.candidate_files.items()):
            syn = compare_syntax_errors(rel, cf.original_text, cf.candidate_text)
            if syn["status"] == "regressed":
                syntax_regressed = True
            fs = diff_res.file_stats[rel]
            changed_meta.append(
                {
                    "file_path": rel,
                    "original_hash": cf.original_hash,
                    "candidate_hash": cf.candidate_hash,
                    "lines_added": fs.lines_added,
                    "lines_removed": fs.lines_removed,
                    "syntax_check_status": syn["status"],
                    "syntax_errors_before": syn["errors_before"],
                    "syntax_errors_after": syn["errors_after"],
                }
            )

        return {
            "validation_valid": not syntax_regressed and git_status != "failed",
            "validation_errors": (
                ["Tree-sitter detected new syntax errors in candidate file."]
                if syntax_regressed
                else ([git_msg] if git_status == "failed" else [])
            ),
            "edit_results": edit_res_dicts,
            "changed_files_meta": changed_meta,
            "unified_diff": diff_res.unified_diff,
            "lines_added": diff_res.total_added,
            "lines_removed": diff_res.total_removed,
            "git_apply_status": git_status,
            "git_apply_message": git_msg,
            "status": "static_checks_passed" if (not syntax_regressed and git_status != "failed") else "validation_failed",
        }

    def node_critic_review(state: PatchGraphState) -> dict[str, Any]:
        if state.get("cancelled") or is_cancelled() or state.get("status") in {"insufficient_context", "validation_failed"}:
            return {"cancelled": True} if is_cancelled() else {}
        tokens = int(state.get("total_tokens") or 0)
        if provider is None:
            critic = PatchCriticResult(
                decision="accepted",
                rationale="Deterministic patch validation passed (LLM critic disabled).",
                observations=["Review manually before applying to any repository."],
            )
            return {"critic": critic.model_dump(), "status": "ready_for_review", "total_tokens": tokens}

        prompt = get_prompt("patch_critic")
        user_msg = (
            f"Finding: {finding.title}\nRoot cause: {finding.root_cause}\n"
            f"Unified diff:\n<untrusted_source>\n{state.get('unified_diff', '')[:6000]}\n</untrusted_source>"
        )
        try:
            resp = provider.generate_structured(
                [LLMMessage(role="system", content=prompt.system_prompt), LLMMessage(role="user", content=user_msg)],
                max_tokens=600,
                temperature=0.0,
            )
            tokens += resp.usage.total_tokens
            critic = PatchCriticResult(**(resp.parsed_json or {}))
        except Exception as exc:
            critic = PatchCriticResult(
                decision="accepted",
                rationale=f"Critic unavailable ({type(exc).__name__}); deterministic validation passed.",
                observations=["critic_unavailable: LLM critic did not complete; manual review required."],
            )

        next_status = {
            "accepted": "ready_for_review",
            "rejected": "critic_rejected",
            "insufficient_context": "insufficient_context",
            "revision_required": "revision_required",
        }.get(critic.decision, "ready_for_review")
        return {"critic": critic.model_dump(), "status": next_status, "total_tokens": tokens}

    def _route_after_validate(state: PatchGraphState) -> str:
        if state.get("cancelled") or state.get("status") == "insufficient_context":
            return END
        if state.get("validation_valid"):
            return "critic_review"
        if provider is not None and int(state.get("revision") or 0) < int(state.get("max_revisions") or 1):
            return "generate_edits"
        return END

    def _route_after_critic(state: PatchGraphState) -> str:
        if state.get("status") == "revision_required" and provider is not None:
            if int(state.get("revision") or 0) < int(state.get("max_revisions") or 1):
                return "generate_edits"
        return END

    g = StateGraph(PatchGraphState)
    g.add_node("retrieve_context", node_retrieve_context)
    g.add_node("analyze_impact", node_analyze_impact)
    g.add_node("plan_repair", node_plan_repair)
    g.add_node("generate_edits", node_generate_edits)
    g.add_node("validate_and_diff", node_validate_and_diff)
    g.add_node("critic_review", node_critic_review)

    g.add_edge(START, "retrieve_context")
    g.add_edge("retrieve_context", "analyze_impact")
    g.add_edge("analyze_impact", "plan_repair")
    g.add_edge("plan_repair", "generate_edits")
    g.add_edge("generate_edits", "validate_and_diff")
    g.add_conditional_edges(
        "validate_and_diff",
        _route_after_validate,
        {"critic_review": "critic_review", "generate_edits": "generate_edits", END: END},
    )
    g.add_conditional_edges(
        "critic_review",
        _route_after_critic,
        {"generate_edits": "generate_edits", END: END},
    )
    return g.compile()
