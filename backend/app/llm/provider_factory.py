"""Factory Pattern for vendor-agnostic LLM provider creation & sanitized status."""

from __future__ import annotations

from typing import Any

from app.core.config import Settings, get_settings
from app.llm.base import LLMProvider
from app.llm.capabilities import get_capabilities
from app.llm.exceptions import LLMProviderNotConfiguredError
from app.llm.gemini_provider import GeminiProvider
from app.llm.groq_provider import GroqProvider
from app.llm.ollama_provider import OllamaProvider


def create_llm_provider(settings: Settings | None = None) -> LLMProvider:
    cfg = settings or get_settings()
    name = cfg.llm_provider.lower().strip()

    if name == "gemini":
        if not cfg.gemini_api_key or not cfg.llm_model.strip():
            raise LLMProviderNotConfiguredError(
                "Gemini requires GEMINI_API_KEY and LLM_MODEL to be configured."
            )
        return GeminiProvider(
            api_key=cfg.gemini_api_key,
            model=cfg.llm_model.strip(),
            allow_cloud_code_transfer=cfg.llm_allow_cloud_code_transfer,
            timeout_seconds=cfg.llm_timeout_seconds,
        )

    if name == "groq":
        if not cfg.groq_api_key or not cfg.llm_model.strip():
            raise LLMProviderNotConfiguredError(
                "Groq requires GROQ_API_KEY and LLM_MODEL to be configured."
            )
        return GroqProvider(
            api_key=cfg.groq_api_key,
            model=cfg.llm_model.strip(),
            allow_cloud_code_transfer=cfg.llm_allow_cloud_code_transfer,
            timeout_seconds=cfg.llm_timeout_seconds,
        )

    if name == "ollama":
        model = cfg.ollama_model.strip() or cfg.llm_model.strip()
        if not model:
            raise LLMProviderNotConfiguredError("Ollama requires OLLAMA_MODEL to be configured.")
        return OllamaProvider(
            base_url=cfg.ollama_base_url,
            model=model,
            timeout_seconds=cfg.llm_timeout_seconds,
        )

    raise LLMProviderNotConfiguredError(
        "LLM_PROVIDER is set to 'disabled'. Configure ollama, gemini, or groq to enable LLM reasoning."
    )


def get_llm_status(settings: Settings | None = None) -> dict[str, Any]:
    """Return sanitized LLM configuration & health (never exposes API keys or secrets)."""
    cfg = settings or get_settings()
    name = cfg.llm_provider.lower().strip()
    model = (cfg.ollama_model or cfg.llm_model) if name == "ollama" else cfg.llm_model
    caps = get_capabilities(name, model)
    status_info: dict[str, Any] = {
        "provider": name,
        "model": model or None,
        "configured": False,
        "reachable": False,
        "is_cloud": caps.is_cloud,
        "paid_usage_allowed": cfg.llm_allow_paid_usage,
        "cloud_transfer_allowed": cfg.llm_allow_cloud_code_transfer,
        "capabilities": {
            "supports_json_mode": caps.supports_json_mode,
            "supports_tool_calling": caps.supports_tool_calling,
            "supports_streaming": caps.supports_streaming,
            "max_context_tokens": caps.max_context_tokens,
            "notes": caps.notes,
        },
        "budgets": {
            "rpm_limit": cfg.llm_rpm_limit,
            "tpm_limit": cfg.llm_tpm_limit,
            "daily_request_budget": cfg.llm_daily_request_budget,
            "audit_max_token_budget": cfg.audit_max_token_budget,
        },
        "error": None,
    }
    try:
        provider = create_llm_provider(cfg)
        health = provider.health_check()
        status_info["configured"] = bool(health.get("configured"))
        status_info["reachable"] = bool(health.get("reachable", health.get("configured")))
        if "available_models" in health:
            status_info["available_models"] = health["available_models"]
    except LLMProviderNotConfiguredError as exc:
        status_info["error"] = str(exc)
    return status_info
