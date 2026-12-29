"""Model capability metadata (conservative defaults — never assumes native tool calling)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelCapabilities:
    supports_json_mode: bool
    supports_tool_calling: bool
    supports_streaming: bool
    is_cloud: bool
    max_context_tokens: int
    notes: str = ""


def get_capabilities(provider: str, model: str) -> ModelCapabilities:
    p = provider.lower().strip()
    m = model.lower().strip()
    if p == "gemini":
        return ModelCapabilities(
            supports_json_mode=True,
            supports_tool_calling=True,
            supports_streaming=True,
            is_cloud=True,
            max_context_tokens=128_000,
            notes="Free-tier models rotate; verify active model ID and quotas in Google AI Studio.",
        )
    if p == "groq":
        return ModelCapabilities(
            supports_json_mode=True,
            supports_tool_calling="qwen" in m or "gpt-oss" in m or "llama" in m,
            supports_streaming=True,
            is_cloud=True,
            max_context_tokens=32_000,
            notes="Strict free-tier RPM/TPM/RPD caps apply; check Groq Console Limits.",
        )
    if p == "ollama":
        return ModelCapabilities(
            supports_json_mode=True,
            supports_tool_calling=False,
            supports_streaming=True,
            is_cloud=False,
            max_context_tokens=8_192 if ("1b" in m or "3b" in m) else 16_384,
            notes="Local offline inference; no cloud code transfer or per-token API fees.",
        )
    return ModelCapabilities(
        supports_json_mode=False,
        supports_tool_calling=False,
        supports_streaming=False,
        is_cloud=False,
        max_context_tokens=0,
        notes="No LLM provider configured; deterministic scanners still operate.",
    )
