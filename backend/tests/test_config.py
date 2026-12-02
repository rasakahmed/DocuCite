"""Unit tests for centralized Settings validation and invariants."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_parses_comma_separated_cors_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, https://docucite.example.com")
    settings = Settings(_env_file=None)
    assert settings.cors_origins == [
        "http://localhost:3000",
        "https://docucite.example.com",
    ]


def test_settings_parses_json_array_cors_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:3000","http://127.0.0.1:3000"]')
    settings = Settings(_env_file=None)
    assert settings.cors_origins == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def test_settings_rejects_overlap_greater_or_equal_to_chunk_size() -> None:
    with pytest.raises(ValidationError, match="chunk_overlap_tokens"):
        Settings(_env_file=None, chunk_size_tokens=200, chunk_overlap_tokens=200)


def test_settings_rejects_default_jwt_secret_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, app_env="production")
