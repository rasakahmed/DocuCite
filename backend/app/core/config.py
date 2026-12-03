"""Centralized environment-driven configuration using Pydantic Settings v2."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded strictly from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "DocuCite"
    app_env: Literal["development", "test", "production"] = "development"
    app_debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    api_v1_prefix: str = "/api/v1"

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://docucite:change_me_in_local_env@localhost:5433/docucite",
        description="Async SQLAlchemy PostgreSQL connection URL.",
    )
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=100)

    # Auth & Security
    jwt_secret_key: str = Field(
        default="dev-only-override-via-env-at-least-32-chars",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, ge=5)
    refresh_token_expire_days: int = Field(default=7, ge=1)
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # Private File Storage
    storage_dir: Path = Path("./storage/uploads")
    max_upload_size_mb: int = Field(default=25, ge=1, le=200)
    allowed_mime_types: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["application/pdf", "text/plain"]
    )

    # Chunking
    chunk_size_tokens: int = Field(default=500, ge=64, le=4096)
    chunk_overlap_tokens: int = Field(default=80, ge=0, le=1024)

    # Embeddings
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = Field(default=384, ge=64, le=4096)
    embedding_batch_size: int = Field(default=32, ge=1, le=512)

    # Retrieval
    retrieval_default_mode: Literal["vector", "keyword", "hybrid"] = "hybrid"
    retrieval_top_k: int = Field(default=6, ge=1, le=50)
    retrieval_candidate_k: int = Field(default=20, ge=1, le=200)
    rrf_k: int = Field(default=60, ge=1, le=500)

    # Rate Limiting (in-memory sliding window; no Redis required for MVP)
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = Field(default=20, ge=1, le=1000)
    rate_limit_upload_per_minute: int = Field(default=30, ge=1, le=1000)
    rate_limit_chat_per_minute: int = Field(default=30, ge=1, le=1000)

    # LLM Generation Provider Abstraction
    llm_provider: Literal[
        "gemini", "openai", "groq", "openai_compatible", "ollama", "extractive"
    ] = "gemini"
    llm_model: str = "gemini-2.5-flash"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    llm_max_output_tokens: int = Field(default=1024, ge=64, le=8192)

    @field_validator("cors_origins", "allowed_mime_types", mode="before")
    @classmethod
    def parse_string_list(cls, value: object) -> list[str]:
        """Support both JSON array strings and comma-separated env values."""
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [part.strip() for part in raw.split(",") if part.strip()]
        raise ValueError("Expected a list of strings, JSON array, or comma-separated string.")

    @model_validator(mode="after")
    def validate_invariants(self) -> "Settings":
        """Ensure cross-field configuration invariants hold at startup."""
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("chunk_overlap_tokens must be strictly less than chunk_size_tokens.")
        if (
            self.app_env == "production"
            and self.jwt_secret_key == "dev-only-override-via-env-at-least-32-chars"
        ):
            raise ValueError("JWT_SECRET_KEY must be explicitly set in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()
