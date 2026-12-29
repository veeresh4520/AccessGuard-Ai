# LLM Provider Abstraction & Free-First Setup (Phase 5)

All agents depend solely on the abstract `LLMProvider` interface (`backend/app/llm/base.py`), implementing the **Strategy Pattern**, **Factory Pattern** (`provider_factory.py`), and **Dependency Inversion**.

## Supported Providers

| Provider | Config Value | Local / Cloud | API Key Required | Privacy Gate |
| :--- | :--- | :--- | :--- | :--- |
| Disabled (default) | `disabled` | Offline | No | Deterministic scanners still run |
| Ollama | `ollama` | **Local** | No | No cloud transfer; free on local hardware |
| Google Gemini | `gemini` | Cloud | `GEMINI_API_KEY` | Requires `LLM_ALLOW_CLOUD_CODE_TRANSFER=true` |
| Groq | `groq` | Cloud | `GROQ_API_KEY` | Requires `LLM_ALLOW_CLOUD_CODE_TRANSFER=true` |

## Reliability Controls

- **Distributed Redis Rate Limiter** (`rate_limiter.py`): Atomic Lua script enforces RPM, TPM, and daily request budgets without burning quota on rejected calls; falls back to a thread-safe in-memory limiter if Redis is unavailable.
- **Retry Policy** (`retry_policy.py`): Bounded exponential backoff with jitter respecting `Retry-After`. Retries only transient errors (`LLMRateLimitError`, `LLMTimeoutError`, `LLMUnavailableError`); never retries `LLMAuthError`, `LLMQuotaExhaustedError`, `LLMPrivacyBlockedError`, or `LLMInvalidOutputError`.
- **Circuit Breaker** (`circuit_breaker.py`): Thread-safe `closed` / `open` / `half_open` state machine. Local rate-limit rejections do not trip the upstream circuit breaker.
- **Usage Tracker** (`usage_tracker.py`): Tracks `measured` (from provider metadata) vs. `estimated` (~4 chars/token) usage separately.

## Free-Tier & Billing Safety

- Provider free-tier model rosters rotate frequently (verify active model IDs in Google AI Studio or Groq Console rather than hardcoding retired IDs).
- **Important:** `LLM_ALLOW_PAID_USAGE=false` is an application-side guard only — always configure hard billing caps inside your cloud provider console.
- Free-tier cloud APIs may log or review prompts; keep `LLM_ALLOW_CLOUD_CODE_TRANSFER=false` for private code and use local **Ollama** instead.
- Secret-flagged files (`cloud_transfer_blocked=true`) are excluded from all cloud LLM specialist and critic prompts.

## Local Ollama Setup (Windows + Docker)

Local Ollama detected on this machine with `qwen2.5:3b` (1.9 GB) and `llama3.2:1b` (1.3 GB). To enable it in `.env`:

```env
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=qwen2.5:3b
```
