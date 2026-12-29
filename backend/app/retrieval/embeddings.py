import hashlib
import math
import re
import time
from abc import ABC, abstractmethod
from functools import lru_cache

import httpx

from app.core.config import get_settings

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")
_CAMEL_RE = re.compile(r"([a-z0-9])([A-Z])")


class EmbeddingProviderError(Exception):
    """Sanitized embedding provider error."""


class EmbeddingProvider(ABC):
    provider_name: str
    model_name: str
    model_version: str
    dimension: int

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    @abstractmethod
    def embed_query(self, query: str) -> list[float]: ...

    @abstractmethod
    def health_check(self) -> bool: ...


def _tokenize_for_hash(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in _TOKEN_RE.findall(text):
        lower = raw.lower()
        tokens.append(lower)
        split = _CAMEL_RE.sub(r"\1 \2", raw).replace("_", " ").lower().split()
        if len(split) > 1:
            tokens.extend(split)
        # Character 3-grams capture partial identifier/code similarity
        if 3 <= len(lower) <= 32:
            for i in range(len(lower) - 2):
                tokens.append(f"#{lower[i:i+3]}")
    return tokens


class LocalHashEmbeddingProvider(EmbeddingProvider):
    """Deterministic, offline, zero-external-leakage feature-hashing dense embeddings.

    NOTE: This is a lightweight lexical/subword dense vector provider suitable for
    local dev, CI, and privacy-first testing. Configure EMBEDDING_PROVIDER=openai_compatible
    with ALLOW_EXTERNAL_EMBEDDINGS=true for neural transformer embeddings.
    """

    def __init__(self, model_name: str = "local-hash-code-v1", model_version: str = "1.0.0", dimension: int = 384) -> None:
        self.provider_name = "local_hash"
        self.model_name = model_name
        self.model_version = model_version
        self.dimension = dimension

    def _encode_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        counts: dict[str, int] = {}
        for tok in _tokenize_for_hash(text):
            counts[tok] = counts.get(tok, 0) + 1

        for tok, freq in counts.items():
            digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            weight = 1.0 + math.log(freq)
            if tok.startswith("#"):
                weight *= 0.35
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [round(v / norm, 6) for v in vec]
        return vec

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode_one(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._encode_one(query)

    def health_check(self) -> bool:
        return len(self.embed_query("health")) == self.dimension


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    """Configurable external/local OpenAI-compatible embeddings API (OpenAI, Ollama, vLLM)."""

    def __init__(
        self,
        api_base: str,
        api_key: str | None,
        model_name: str,
        model_version: str,
        dimension: int,
        timeout_seconds: float = 15.0,
    ) -> None:
        self.provider_name = "openai_compatible"
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key
        self.model_name = model_name
        self.model_version = model_version
        self.dimension = dimension
        self.timeout_seconds = timeout_seconds

    def _call(self, inputs: list[str]) -> list[list[float]]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        last_err: Exception | None = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    res = client.post(
                        f"{self.api_base}/embeddings",
                        headers=headers,
                        json={"model": self.model_name, "input": inputs},
                    )
                if res.status_code == 429 and attempt < 2:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                res.raise_for_status()
                data = res.json()["data"]
                vectors = [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]
                if len(vectors) != len(inputs):
                    raise EmbeddingProviderError(
                        f"Embedding count mismatch: expected {len(inputs)}, got {len(vectors)}."
                    )
                for v in vectors:
                    if len(v) != self.dimension:
                        raise EmbeddingProviderError(
                            f"Embedding dimension mismatch: expected {self.dimension}, got {len(v)}."
                        )
                return vectors
            except EmbeddingProviderError:
                raise
            except Exception as exc:
                last_err = exc
                if attempt < 2:
                    time.sleep(0.5 * (attempt + 1))
        raise EmbeddingProviderError(f"Embedding provider request failed: {type(last_err).__name__}")

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._call(texts) if texts else []

    def embed_query(self, query: str) -> list[float]:
        return self._call([query])[0]

    def health_check(self) -> bool:
        try:
            return len(self.embed_query("ping")) == self.dimension
        except EmbeddingProviderError:
            return False


@lru_cache(maxsize=1)
def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    if settings.embedding_provider == "openai_compatible":
        if not settings.allow_external_embeddings:
            raise EmbeddingProviderError(
                "External embedding provider requires ALLOW_EXTERNAL_EMBEDDINGS=true."
            )
        if not settings.embedding_api_base:
            raise EmbeddingProviderError("EMBEDDING_API_BASE must be set for openai_compatible provider.")
        return OpenAICompatibleEmbeddingProvider(
            api_base=settings.embedding_api_base,
            api_key=settings.embedding_api_key,
            model_name=settings.embedding_model,
            model_version=settings.embedding_model_version,
            dimension=settings.embedding_dimension,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    return LocalHashEmbeddingProvider(
        model_name=settings.embedding_model,
        model_version=settings.embedding_model_version,
        dimension=settings.embedding_dimension,
    )
