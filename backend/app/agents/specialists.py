"""Supervisor, 4 specialist agents, and Critic agent using versioned prompts + LLM abstraction."""

from __future__ import annotations

import time
import uuid
from typing import Any

from app.agents.evidence_validator import compute_finding_fingerprint
from app.agents.schemas import (
    AuditTaskSpec,
    CandidateFindingSchema,
    CriticReviewDecision,
    SpecialistLiteral,
)
from app.agents.tools import AgentToolkit
from app.llm.base import LLMMessage, LLMProvider
from app.llm.circuit_breaker import CircuitBreaker
from app.llm.exceptions import LLMError
from app.llm.rate_limiter import RedisRateLimiter
from app.llm.retry_policy import RetryPolicy
from app.llm.usage_tracker import UsageTracker
from app.prompts.registry import get_prompt


def _format_untrusted_context(items: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    for it in items:
        rel = it.get("relative_path", "unknown")
        s = it.get("start_line", 1)
        e = it.get("end_line", s)
        raw = str(it.get("content") or "")
        numbered = "\n".join(f"{s + idx}: {line}" for idx, line in enumerate(raw.splitlines()))
        blocks.append(f"<untrusted_source path=\"{rel}\" lines=\"{s}-{e}\">\n{numbered}\n</untrusted_source>")
    return "\n\n".join(blocks)


def _invoke_llm_json(
    *,
    agent_name: str,
    provider: LLMProvider,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int,
    rate_limiter: RedisRateLimiter | None,
    retry_policy: RetryPolicy | None,
    circuit_breaker: CircuitBreaker | None,
    usage_tracker: UsageTracker | None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    meta: dict[str, Any] = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "token_measurement": "none",
        "latency_ms": 0.0,
        "error": None,
        "provider": provider.provider_name,
        "model": provider.model_name,
    }
    est_tokens = provider.estimate_tokens(system_prompt + user_prompt) + max_tokens
    if usage_tracker and not usage_tracker.has_budget(estimated_tokens=est_tokens):
        meta["error"] = "audit_token_budget_exhausted"
        return None, meta

    def _call():
        if circuit_breaker:
            circuit_breaker.before_call()
        if rate_limiter:
            # Local rate limit rejections are NOT upstream provider failures
            try:
                rate_limiter.acquire(provider.provider_name, estimated_tokens=est_tokens)
            except LLMError as rl_exc:
                setattr(rl_exc, "_is_local_rate_limit", True)
                raise
        return provider.generate_structured(
            [
                LLMMessage(role="system", content=system_prompt),
                LLMMessage(role="user", content=user_prompt),
            ],
            max_tokens=max_tokens,
            temperature=0.0,
        )

    try:
        resp = retry_policy.execute(_call) if retry_policy else _call()
        if circuit_breaker:
            circuit_breaker.record_success()
        meta["prompt_tokens"] = resp.usage.prompt_tokens
        meta["completion_tokens"] = resp.usage.completion_tokens
        meta["token_measurement"] = resp.usage.measurement
        meta["latency_ms"] = resp.latency_ms
        if usage_tracker:
            usage_tracker.record(
                agent_name=agent_name,
                provider=resp.provider,
                model=resp.model,
                usage=resp.usage,
                latency_ms=resp.latency_ms,
                status="ok",
            )
        return resp.parsed_json, meta
    except LLMError as exc:
        if circuit_breaker and exc.retryable and not getattr(exc, "_is_local_rate_limit", False):
            circuit_breaker.record_failure()
        meta["error"] = f"{exc.code}: {exc}"
        if usage_tracker:
            usage_tracker.record(
                agent_name=agent_name,
                provider=provider.provider_name,
                model=provider.model_name,
                usage=_zero_usage(),
                latency_ms=0.0,
                status="error",
                error_code=exc.code,
            )
        return None, meta


def _zero_usage():
    from app.llm.base import TokenUsage

    return TokenUsage(prompt_tokens=0, completion_tokens=0, total_tokens=0, measurement="estimated")


def run_supervisor_planning(
    *,
    overview: dict[str, Any],
    scanner_findings: list[dict[str, Any]],
    max_tasks: int = 8,
) -> list[AuditTaskSpec]:
    """Deterministic supervisor planning (bounded, predictable, zero wasted LLM tokens)."""
    files: list[str] = list(overview.get("eligible_files") or [])[:25]
    sec_targets = sorted({str(f.get("relative_path")) for f in scanner_findings if f.get("relative_path")}) or files[:6]

    specs: list[AuditTaskSpec] = [
        AuditTaskSpec(
            task_id=str(uuid.uuid4()),
            agent_name="bug_detection",
            objective="Detect logical errors, null handling bugs, division by zero, and exception swallowing.",
            target_files=files[:6],
            retrieval_queries=["error exception null balance divide return transaction"],
            priority=1,
            token_budget=3000,
        ),
        AuditTaskSpec(
            task_id=str(uuid.uuid4()),
            agent_name="security",
            objective="Audit auth/authorization, SQL/command injection, input validation, and redacted scanner evidence.",
            target_files=sec_targets[:6],
            retrieval_queries=["auth login token permission sql query exec password"],
            priority=1,
            token_budget=3000,
        ),
        AuditTaskSpec(
            task_id=str(uuid.uuid4()),
            agent_name="edge_case",
            objective="Identify missing negative/zero/empty/boundary checks, duplicates, and failure handling gaps.",
            target_files=files[:6],
            retrieval_queries=["amount negative empty null duplicate retry timeout"],
            priority=2,
            token_budget=2500,
        ),
        AuditTaskSpec(
            task_id=str(uuid.uuid4()),
            agent_name="performance",
            objective="Detect N+1 queries, nested loops, unbounded collections, and resource leaks.",
            target_files=files[:6],
            retrieval_queries=["for while loop query select findAll fetch async"],
            priority=2,
            token_budget=2500,
        ),
    ]
    return specs[:max_tasks]


def run_specialist_agent(
    *,
    task: AuditTaskSpec,
    toolkit: AgentToolkit,
    provider: LLMProvider | None,
    max_output_tokens: int = 1200,
    rate_limiter: RedisRateLimiter | None = None,
    retry_policy: RetryPolicy | None = None,
    circuit_breaker: CircuitBreaker | None = None,
    usage_tracker: UsageTracker | None = None,
) -> tuple[list[CandidateFindingSchema], dict[str, Any], set[str]]:
    t0 = time.perf_counter()
    prompt = get_prompt(task.agent_name)
    reviewed_files: set[str] = set()
    candidates: list[CandidateFindingSchema] = []

    run_record: dict[str, Any] = {
        "agent_name": task.agent_name,
        "task_id": task.task_id,
        "prompt_name": prompt.name,
        "prompt_version": prompt.version,
        "prompt_checksum": prompt.checksum,
        "llm_provider": provider.provider_name if provider else "disabled",
        "llm_model": provider.model_name if provider else None,
        "status": "completed",
        "findings_count": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "token_measurement": "none",
        "duration_ms": 0.0,
        "error_message": None,
    }

    # Identify files flagged as containing secrets so raw content is NEVER sent to cloud LLMs
    blocked_paths: set[str] = {
        str(f.get("relative_path") or "").replace("\\", "/").lstrip("./")
        for f in toolkit.get_scanner_findings()
        if (f.get("metadata") or {}).get("cloud_transfer_blocked")
    }

    def _is_blocked_for_provider(rel_path: str) -> bool:
        norm = rel_path.replace("\\", "/").lstrip("./")
        return bool(provider is not None and provider.is_cloud and norm in blocked_paths)

    # Gather real source context using permission-checked tools (never fabricated)
    ctx_items: list[dict[str, Any]] = []
    seen_spans: set[tuple[str, int, int]] = set()
    for q in task.retrieval_queries[:2]:
        ctx = toolkit.retrieve_context(q, top_k=4, token_budget=min(task.token_budget, 2000))
        for it in ctx.get("items", []):
            if _is_blocked_for_provider(it["relative_path"]):
                continue
            key = (it["relative_path"], it["start_line"], it["end_line"])
            if key not in seen_spans:
                seen_spans.add(key)
                ctx_items.append(it)
                reviewed_files.add(it["relative_path"])

    # Ensure target files are included even if RAG index hasn't been built yet
    for rel in task.target_files[:3]:
        if _is_blocked_for_provider(rel):
            continue
        if rel not in reviewed_files:
            content = toolkit.get_file_content(rel)
            if content:
                lines = content.splitlines()
                ctx_items.append(
                    {
                        "relative_path": rel,
                        "start_line": 1,
                        "end_line": max(1, len(lines)),
                        "content": "\n".join(lines[:160]),
                    }
                )
                reviewed_files.add(rel)

    if provider is None:
        run_record["status"] = "skipped_no_llm"
        run_record["duration_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        return candidates, run_record, reviewed_files

    if not ctx_items:
        run_record["status"] = "skipped_insufficient_context"
        run_record["duration_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        return candidates, run_record, reviewed_files

    scanner_context = ""
    if task.agent_name == "security":
        sf = toolkit.get_scanner_findings()
        safe_sf = [
            f for f in sf if not (f.get("metadata") or {}).get("cloud_transfer_blocked") or not provider.is_cloud
        ][:8]
        if safe_sf:
            scanner_context = "\nDeterministic scanner evidence (values redacted):\n" + "\n".join(
                f"- {f['relative_path']}:{f['start_line']} [{f['rule_id']}] {f['title']}" for f in safe_sf
            )

    user_prompt = (
        f"Task objective: {task.objective}\n"
        f"{scanner_context}\n\n"
        f"Inspect ONLY the untrusted source excerpts below:\n\n"
        f"{_format_untrusted_context(ctx_items[:5])}"
    )

    parsed, meta = _invoke_llm_json(
        agent_name=task.agent_name,
        provider=provider,
        system_prompt=prompt.system_prompt,
        user_prompt=user_prompt,
        max_tokens=max_output_tokens,
        rate_limiter=rate_limiter,
        retry_policy=retry_policy,
        circuit_breaker=circuit_breaker,
        usage_tracker=usage_tracker,
    )
    run_record["prompt_tokens"] = meta["prompt_tokens"]
    run_record["completion_tokens"] = meta["completion_tokens"]
    run_record["token_measurement"] = meta["token_measurement"]
    run_record["duration_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    if parsed is None:
        run_record["status"] = "failed"
        run_record["error_message"] = meta["error"]
        return candidates, run_record, reviewed_files

    raw_findings = parsed.get("findings")
    if isinstance(raw_findings, list):
        for item in raw_findings[:10]:
            if not isinstance(item, dict):
                continue
            try:
                cand = CandidateFindingSchema(
                    source_type="agent",
                    agent_name=task.agent_name,
                    category=str(item.get("category") or "logical_error")[:60],
                    title=str(item.get("title") or "Potential issue")[:240],
                    severity=_norm_severity(item.get("severity")),
                    confidence=_norm_confidence(item.get("confidence")),
                    relative_path=str(item.get("relative_path") or ""),
                    start_line=int(item.get("start_line") or 1),
                    end_line=int(item.get("end_line") or item.get("start_line") or 1),
                    original_excerpt=str(item.get("original_excerpt") or "")[:1500],
                    root_cause=str(item.get("root_cause") or "")[:1000],
                    failure_explanation=str(item.get("failure_explanation") or "")[:1000],
                    trigger_conditions=str(item.get("trigger_conditions") or "")[:600],
                    failure_scenario=str(item.get("failure_scenario") or "")[:800],
                    impact=str(item.get("impact") or "")[:600],
                    suggested_fix=str(item.get("suggested_fix") or "")[:800],
                    suggested_code=str(item.get("suggested_code") or "")[:1500],
                    suggested_tests=[str(t)[:240] for t in (item.get("suggested_tests") or [])[:6]],
                    prompt_version=prompt.version,
                    llm_model=provider.model_name,
                )
                cand.fingerprint = compute_finding_fingerprint(cand)
                candidates.append(cand)
            except Exception:
                continue

    run_record["findings_count"] = len(candidates)
    return candidates, run_record, reviewed_files


def run_critic_agent(
    *,
    candidates: list[CandidateFindingSchema],
    toolkit: AgentToolkit,
    provider: LLMProvider | None,
    max_output_tokens: int = 1200,
    rate_limiter: RedisRateLimiter | None = None,
    retry_policy: RetryPolicy | None = None,
    circuit_breaker: CircuitBreaker | None = None,
    usage_tracker: UsageTracker | None = None,
) -> tuple[list[CriticReviewDecision], dict[str, Any]]:
    t0 = time.perf_counter()
    prompt = get_prompt("critic")
    run_record: dict[str, Any] = {
        "agent_name": "critic",
        "task_id": None,
        "prompt_name": prompt.name,
        "prompt_version": prompt.version,
        "prompt_checksum": prompt.checksum,
        "llm_provider": provider.provider_name if provider else "disabled",
        "llm_model": provider.model_name if provider else None,
        "status": "completed",
        "findings_count": len(candidates),
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "token_measurement": "none",
        "duration_ms": 0.0,
        "error_message": None,
    }

    if not candidates:
        run_record["status"] = "skipped_no_candidates"
        return [], run_record

    # Deterministic fallback review when LLM is disabled
    if provider is None:
        decisions = [
            CriticReviewDecision(
                fingerprint=c.fingerprint,
                decision="accept" if c.source_type == "scanner" else "insufficient_evidence",
                reviewed_severity=c.severity,
                rationale=(
                    "Supported by deterministic static scanner evidence (LLM critic disabled)."
                    if c.source_type == "scanner"
                    else "LLM critic disabled; requires manual or LLM review."
                ),
            )
            for c in candidates
        ]
        run_record["status"] = "completed_deterministic"
        run_record["duration_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        return decisions, run_record

    # Skip sending cloud-blocked redacted secret findings OR any finding on secret-flagged files to cloud LLMs
    blocked_paths: set[str] = {
        str(f.get("relative_path") or "").replace("\\", "/").lstrip("./")
        for f in toolkit.get_scanner_findings()
        if (f.get("metadata") or {}).get("cloud_transfer_blocked")
    }
    reviewable = [
        c
        for c in candidates[:12]
        if not (
            provider.is_cloud
            and (
                any(ev.get("cloud_transfer_blocked") for ev in c.scanner_evidence)
                or c.relative_path.replace("\\", "/").lstrip("./") in blocked_paths
            )
        )
    ]
    blocked_decisions = [
        CriticReviewDecision(
            fingerprint=c.fingerprint,
            decision="accept",
            reviewed_severity=c.severity,
            rationale="Secret scanner finding kept without sending redacted file content to cloud LLM.",
        )
        for c in candidates
        if c not in reviewable
    ]

    if not reviewable:
        run_record["duration_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        return blocked_decisions, run_record

    lines = []
    for c in reviewable:
        src = toolkit.get_source_range(c.relative_path, max(1, c.start_line - 2), c.end_line + 2)
        lines.append(
            f"Fingerprint: {c.fingerprint}\n"
            f"Title: {c.title} | Severity: {c.severity} | Category: {c.category} | Agent: {c.agent_name}\n"
            f"Location: {c.relative_path}:{c.start_line}-{c.end_line}\n"
            f"Claimed root cause: {c.root_cause}\n"
            f"<untrusted_source>\n{src or c.original_excerpt}\n</untrusted_source>"
        )

    parsed, meta = _invoke_llm_json(
        agent_name="critic",
        provider=provider,
        system_prompt=prompt.system_prompt,
        user_prompt="Review these candidate findings:\n\n" + "\n---\n".join(lines),
        max_tokens=max_output_tokens,
        rate_limiter=rate_limiter,
        retry_policy=retry_policy,
        circuit_breaker=circuit_breaker,
        usage_tracker=usage_tracker,
    )
    run_record["prompt_tokens"] = meta["prompt_tokens"]
    run_record["completion_tokens"] = meta["completion_tokens"]
    run_record["token_measurement"] = meta["token_measurement"]
    run_record["duration_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    if parsed is None:
        run_record["status"] = "failed"
        run_record["error_message"] = meta["error"]
        fallback = [
            CriticReviewDecision(
                fingerprint=c.fingerprint,
                decision="accept" if c.source_type == "scanner" else "insufficient_evidence",
                reviewed_severity=c.severity,
                rationale=f"Critic LLM unavailable ({meta['error']}); preserved deterministic status.",
            )
            for c in reviewable
        ]
        return blocked_decisions + fallback, run_record

    review_map: dict[str, CriticReviewDecision] = {}
    for item in parsed.get("reviews") or []:
        if not isinstance(item, dict) or not item.get("fingerprint"):
            continue
        try:
            d = CriticReviewDecision(
                fingerprint=str(item["fingerprint"]),
                decision=item.get("decision", "accept"),
                reviewed_severity=_norm_severity(item["reviewed_severity"]) if item.get("reviewed_severity") else None,
                rationale=str(item.get("rationale") or "")[:600],
                contradictory_evidence=str(item.get("contradictory_evidence") or "")[:400],
            )
            review_map[d.fingerprint] = d
        except Exception:
            continue

    final_decisions = list(blocked_decisions)
    for c in reviewable:
        final_decisions.append(
            review_map.get(
                c.fingerprint,
                CriticReviewDecision(
                    fingerprint=c.fingerprint,
                    decision="accept",
                    reviewed_severity=c.severity,
                    rationale="No explicit rejection returned by critic; preserved validated candidate.",
                ),
            )
        )
    return final_decisions, run_record


def _norm_severity(val: Any) -> Any:
    s = str(val or "medium").lower().strip()
    return s if s in {"critical", "high", "medium", "low", "informational"} else "medium"


def _norm_confidence(val: Any) -> Any:
    c = str(val or "medium").lower().strip()
    return c if c in {"high", "medium", "low"} else "medium"


SPECIALIST_ORDER: tuple[SpecialistLiteral, ...] = ("bug_detection", "security", "edge_case", "performance")
