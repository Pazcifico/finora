from secrets import token_urlsafe

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_allowed_origins_are_trimmed() -> None:
    settings = Settings(
        cors_origins="http://localhost:5173, http://127.0.0.1:5173",
    )

    assert settings.allowed_origins == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


def test_production_rejects_development_origins_and_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FINORA_ENVIRONMENT", "production")
    monkeypatch.setenv("FINORA_SECRET_KEY", "development-only-placeholder-for-tests")
    with pytest.raises(ValidationError):
        Settings(cors_origins="http://localhost:5173")
    with pytest.raises(ValidationError):
        Settings(cors_origins="https://finora.example.com")

    monkeypatch.setenv("FINORA_SECRET_KEY", token_urlsafe(32))
    settings = Settings(
        cors_origins="https://finora.example.com",
        database_url="postgresql+psycopg://finora@database/finora",
    )
    assert settings.cookie_secure
