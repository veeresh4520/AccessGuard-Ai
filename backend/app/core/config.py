from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRET_MARKERS = {
    "replace-with-a-strong-random-secret-at-least-32-chars",
    "dev-only-insecure-secret-change-in-production-32chars",
    "changeme",
    "secret",
}


class Settings(BaseSettings):
    """Centralized, validated application configuration loaded from env vars."""

    # Phase 13: GitHub App integration (disabled by default — least privilege)
    github_integration_enabled: bool = False
    github_review_publishing_enabled: bool = False
    github_fix_pr_enabled: bool = False
    github_app_id: str = ""
    github_app_slug: str = ""
    github_app_client_id: str = ""
    github_app_client_secret: str = ""
    github_app_private_key_path: str = ""
    github_webhook_secret: str = ""
    github_max_webhook_bytes: int = Field(default=5_000_000, ge=1024, le=25_000_000)

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AccessGuard AI"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_v1_prefix: str = "/api/v1"

    # CORS
    cors_allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://accessguard:change_me_local_dev_password@localhost:5432/accessguard_db",
        min_length=1,
    )

    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0", min_length=1)
    redis_socket_timeout: float = Field(default=2.0, gt=0, le=30)

    # Celery
    celery_broker_url: str = Field(default="redis://localhost:6379/1", min_length=1)
    celery_result_backend: str = Field(default="redis://localhost:6379/2", min_length=1)
    celery_task_time_limit: int = Field(default=30, ge=5, le=300)
    celery_task_soft_time_limit: int = Field(default=20, ge=1, le=290)

    # Auth / JWT
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-production-32chars",
        min_length=16,
    )
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)

    # Cookies
    auth_cookie_name: str = Field(default="accessguard_access_token", min_length=1)
    auth_cookie_secure: bool = False
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Task metadata TTL in Redis (seconds)
    task_metadata_ttl_seconds: int = Field(default=3600, ge=60, le=86400)

    # Repository ingestion & storage limits (Phase 2)
    storage_root: str = Field(default="/data/storage", min_length=1)
    max_zip_upload_bytes: int = Field(default=50 * 1024 * 1024, ge=1024)
    max_extracted_repo_bytes: int = Field(default=200 * 1024 * 1024, ge=1024)
    max_repo_file_count: int = Field(default=10_000, ge=1)
    max_individual_file_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_preview_file_bytes: int = Field(default=1 * 1024 * 1024, ge=1024)
    max_zip_compression_ratio: int = Field(default=100, ge=2, le=1000)
    ingestion_timeout_seconds: int = Field(default=180, ge=10, le=900)
    max_concurrent_ingestions_per_user: int = Field(default=2, ge=1, le=10)
    ingestion_max_retries: int = Field(default=2, ge=0, le=5)

    # Repository intelligence limits (Phase 3)
    intelligence_parser_version: str = Field(default="1.0.0", min_length=1)
    max_parsed_file_bytes: int = Field(default=1 * 1024 * 1024, ge=1024)
    max_symbols_per_snapshot: int = Field(default=50_000, ge=100)
    max_graph_nodes: int = Field(default=2_000, ge=10)
    max_graph_edges: int = Field(default=10_000, ge=10)
    max_traversal_depth: int = Field(default=6, ge=1, le=20)
    intelligence_timeout_seconds: int = Field(default=180, ge=10, le=900)

    # Codebase RAG & Embedding settings (Phase 4)
    embedding_provider: Literal["local_hash", "openai_compatible"] = "local_hash"
    embedding_model: str = Field(default="local-hash-code-v1", min_length=1)
    embedding_model_version: str = Field(default="1.0.0", min_length=1)
    embedding_dimension: int = Field(default=384, ge=8, le=4096)
    embedding_api_base: str | None = None
    embedding_api_key: str | None = None
    embedding_timeout_seconds: float = Field(default=15.0, gt=0, le=120)
    embedding_batch_size: int = Field(default=64, ge=1, le=256)
    allow_external_embeddings: bool = False
    chunking_config_version: str = Field(default="1.0.0", min_length=1)
    chunk_max_tokens: int = Field(default=450, ge=64, le=2000)
    chunk_overlap_lines: int = Field(default=4, ge=0, le=40)
    rag_rrf_k: int = Field(default=60, ge=1, le=200)
    rag_default_token_budget: int = Field(default=4000, ge=256, le=32000)

    # Multi-Agent LLM & Deterministic Scanner settings (Phase 5)
    llm_provider: Literal["gemini", "groq", "ollama", "disabled"] = "disabled"
    llm_model: str = ""
    gemini_api_key: str | None = None
    groq_api_key: str | None = None
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = ""
    llm_allow_paid_usage: bool = False
    llm_allow_cloud_code_transfer: bool = False
    llm_timeout_seconds: float = Field(default=60.0, gt=0, le=300)
    llm_max_retries: int = Field(default=3, ge=0, le=6)
    llm_rpm_limit: int = Field(default=10, ge=1, le=1000)
    llm_tpm_limit: int = Field(default=8000, ge=100, le=500000)
    llm_daily_request_budget: int = Field(default=100, ge=1, le=100000)
    llm_max_concurrent_requests: int = Field(default=2, ge=1, le=20)
    llm_max_output_tokens: int = Field(default=1200, ge=64, le=16384)
    llm_circuit_failure_threshold: int = Field(default=3, ge=1, le=20)
    llm_circuit_reset_seconds: int = Field(default=60, ge=5, le=600)
    audit_max_tasks: int = Field(default=12, ge=1, le=50)
    audit_max_token_budget: int = Field(default=30000, ge=1000, le=500000)
    audit_max_duration_seconds: int = Field(default=300, ge=30, le=1800)
    scanner_timeout_seconds: int = Field(default=60, ge=5, le=300)
    scanner_enabled: bool = True

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if self.celery_task_soft_time_limit >= self.celery_task_time_limit:
            raise ValueError(
                "CELERY_TASK_SOFT_TIME_LIMIT must be less than CELERY_TASK_TIME_LIMIT"
            )
        if self.app_env == "production":
            if (
                len(self.jwt_secret_key) < 32
                or self.jwt_secret_key.lower() in _INSECURE_SECRET_MARKERS
            ):
                raise ValueError(
                    "Production requires a strong JWT_SECRET_KEY (>= 32 chars, not a placeholder)."
                )
            if not self.auth_cookie_secure:
                raise ValueError("AUTH_COOKIE_SECURE must be true in production.")
            if "*" in self.cors_origins_list:
                raise ValueError("Wildcard CORS origins are not allowed in production.")
            if "change_me_local_dev_password" in self.database_url:
                raise ValueError(
                    "Default development database password is not allowed in production."
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
