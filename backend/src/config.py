"""Application configuration using pydantic-settings."""

from functools import lru_cache
from typing import Optional

from pydantic import Field, PostgresDsn, RedisDsn, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ───────────────────────────────────────────
    app_name: str = "SkillAI"
    app_version: str = "0.1.0"
    debug: bool = False
    api_prefix: str = "/api/v1"

    # ── Database ──────────────────────────────────────────────
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://skillai:skillai@localhost:5432/skillai",
    )
    database_pool_size: int = 20
    database_max_overflow: int = 10

    # ── Redis ─────────────────────────────────────────────────
    redis_url: RedisDsn = Field(default="redis://localhost:6379/0")
    redis_password: Optional[str] = None

    # ── Authentication ────────────────────────────────────────
    secret_key: str = Field(default="")
    access_token_expire_minutes: int = 60 * 24  # 24 hours
    refresh_token_expire_days: int = 30
    algorithm: str = "HS256"

    # ── Tenant ────────────────────────────────────────────────
    default_tenant_quota: int = 100_000  # max monthly API calls
    default_tenant_tokens_quota: int = 10_000_000  # max monthly tokens

    # ── Rate Limiting ─────────────────────────────────────────
    rate_limit_per_minute: int = 60
    rate_limit_burst: int = 10

    # ── Celery ────────────────────────────────────────────────
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # ── LLM Providers (API Keys set per-tenant via DB) ────────
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    anthropic_base_url: Optional[str] = None
    tongyi_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    zhipu_api_key: Optional[str] = None
    deepseek_api_key: Optional[str] = None
    deepseek_base_url: Optional[str] = None
    wenxin_api_key: Optional[str] = None
    wenxin_secret_key: Optional[str] = None
    minimax_api_key: Optional[str] = None
    minimax_group_id: Optional[str] = None

    # ── CORS ──────────────────────────────────────────────────
    cors_origins: list[str] = Field(default=["http://localhost:3000", "http://localhost:5173"])

    @model_validator(mode="after")
    def _check_secret_key(self) -> "Settings":
        if not self.secret_key:
            import secrets
            import warnings
            self.secret_key = secrets.token_urlsafe(32)
            warnings.warn(
                "SECRET_KEY not set — using ephemeral key. "
                "Set SECRET_KEY via environment variable for production!",
                stacklevel=2,
            )
        return self

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    # ── Encryption ────────────────────────────────────────────
    encryption_key: str = ""

    # ── Logging ───────────────────────────────────────────────
    log_level: str = "INFO"
    log_json_format: bool = False


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
