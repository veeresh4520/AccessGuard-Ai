"""Normalized exception hierarchy for LLM providers."""


class LLMError(Exception):
    """Base error for all LLM provider and reliability layer failures."""

    def __init__(self, message: str, *, code: str = "llm_error", retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class LLMProviderNotConfiguredError(LLMError):
    def __init__(self, message: str = "No LLM provider is configured.") -> None:
        super().__init__(message, code="llm_not_configured", retryable=False)


class LLMAuthError(LLMError):
    def __init__(self, message: str = "LLM provider authentication failed.") -> None:
        super().__init__(message, code="llm_auth_error", retryable=False)


class LLMRateLimitError(LLMError):
    def __init__(
        self,
        message: str = "LLM provider rate limit exceeded.",
        *,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message, code="llm_rate_limit", retryable=True)
        self.retry_after = retry_after


class LLMQuotaExhaustedError(LLMError):
    def __init__(self, message: str = "LLM provider or application quota exhausted.") -> None:
        super().__init__(message, code="llm_quota_exhausted", retryable=False)


class LLMTimeoutError(LLMError):
    def __init__(self, message: str = "LLM provider request timed out.") -> None:
        super().__init__(message, code="llm_timeout", retryable=True)


class LLMUnavailableError(LLMError):
    def __init__(self, message: str = "LLM provider is currently unavailable.") -> None:
        super().__init__(message, code="llm_unavailable", retryable=True)


class LLMInvalidOutputError(LLMError):
    def __init__(self, message: str = "LLM returned invalid or malformed structured output.") -> None:
        super().__init__(message, code="llm_invalid_output", retryable=False)


class LLMPrivacyBlockedError(LLMError):
    def __init__(
        self,
        message: str = (
            "Cloud LLM transfer is disabled. Set LLM_ALLOW_CLOUD_CODE_TRANSFER=true "
            "or use local Ollama inference."
        ),
    ) -> None:
        super().__init__(message, code="llm_privacy_blocked", retryable=False)


class LLMContextOverflowError(LLMError):
    def __init__(self, message: str = "Prompt exceeds the model context window.") -> None:
        super().__init__(message, code="llm_context_overflow", retryable=False)


class LLMCircuitOpenError(LLMError):
    def __init__(self, message: str = "Circuit breaker is open for this LLM provider.") -> None:
        super().__init__(message, code="llm_circuit_open", retryable=False)
