"""Typed settings, read from environment variables (and a local .env file in development)."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = Field(default="development", pattern="^(development|production|test)$")
    # No default on purpose: the app must never silently start against an unintended database.
    database_url: str = Field(min_length=1)
    # Only used by the test suite; must point at a disposable database whose name contains "_test".
    test_database_url: str | None = None
    db_connect_timeout_seconds: int = Field(default=2, ge=1, le=30)


@lru_cache
def get_settings() -> Settings:
    return Settings()
