"""Token-aware short-term conversation memory window builder."""

from __future__ import annotations


def estimate_tokens(text: str) -> int:
    return max(1, len(text or "") // 4)


def build_bounded_history(
    messages: list[dict[str, str]],
    *,
    max_messages: int = 8,
    token_budget: int = 1200,
) -> tuple[list[dict[str, str]], int]:
    """Select the most recent messages fitting within the token budget (preserving chronological order)."""
    selected: list[dict[str, str]] = []
    used = 0
    for msg in reversed(messages[-max_messages:]):
        cost = estimate_tokens(msg.get("content") or "")
        if used + cost > token_budget and selected:
            break
        selected.append(msg)
        used += cost
    selected.reverse()
    return selected, used
