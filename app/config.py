"""Typed settings, read from environment variables (and a local .env file in development)."""

import re
from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = Field(default="development", pattern="^(development|production|test)$")
    # No default on purpose: the app must never silently start against an unintended database.
    database_url: str = Field(min_length=1)
    # Only used by the test suite; must point at a disposable database whose name contains "_test".
    test_database_url: str | None = None
    db_connect_timeout_seconds: int = Field(default=2, ge=1, le=30)
    # Public origin of the site, used for canonical, Open Graph and sitemap URLs. Never taken from the
    # request, whose Host header the visitor controls.
    site_url: str = "http://127.0.0.1:8000"

    @field_validator("site_url")
    @classmethod
    def _origin_only(cls, value: str) -> str:
        value = value.rstrip("/")
        if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(:\d{1,5})?", value):
            raise ValueError("SITE_URL must be an origin such as https://example.com")
        return value

    @model_validator(mode="after")
    def _https_in_production(self) -> "Settings":
        if self.app_env == "production" and not self.site_url.startswith("https://"):
            raise ValueError("SITE_URL must be set to an https:// origin in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
