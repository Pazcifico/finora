from functools import lru_cache
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_prefix="FINORA_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    environment: Literal["development", "production"] = Field(
        default="development", validation_alias=AliasChoices("FINORA_ENVIRONMENT", "FINORA_ENV")
    )
    secret_key: str = Field(min_length=32, default="development-only-secret-change-me-now")
    database_url: str = "postgresql+psycopg://finora:finora_dev_password@localhost:5432/finora"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    session_seconds: int = Field(default=43_200, ge=300, le=86_400)

    @property
    def cookie_secure(self) -> bool:
        return self.environment == "production"

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_security_settings(self) -> Self:
        for origin in self.allowed_origins:
            parts = urlsplit(origin)
            schemes = ("https",) if self.cookie_secure else ("http", "https")
            if (
                parts.scheme not in schemes
                or not parts.hostname
                or origin != f"{parts.scheme}://{parts.netloc}"
                or parts.username is not None
                or "*" in origin
            ):
                raise ValueError("Configure explicit browser origins")
        if self.cookie_secure and (
            not self.allowed_origins
            or self.secret_key.startswith(("development-only-", "replace-with-"))
            or "finora_dev_password" in self.database_url
        ):
            raise ValueError("Production requires HTTPS origins and dedicated secrets")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
