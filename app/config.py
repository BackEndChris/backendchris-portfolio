"""Typed settings, read from environment variables (and a local .env file in development)."""

import re
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    # Startup errors end up in logs, so they must never repeat what was configured.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_env: str = Field(default="development", pattern="^(development|production|test)$")
    # No default on purpose: the app must never silently start against an unintended database.
    database_url: SecretStr = Field(min_length=1)
    # Only used by the test suite; must point at a disposable database whose name contains "_test".
    test_database_url: SecretStr | None = None
    db_connect_timeout_seconds: int = Field(default=2, ge=1, le=30)
    # Public origin of the site, used for canonical, Open Graph and sitemap URLs. Never taken from the
    # request, whose Host header the visitor controls.
    site_url: str = "http://127.0.0.1:8000"
    # Enables the admin panel (with an account set up by `python -m app.admin setup`). Unset or empty: off.
    admin_secret_key: SecretStr | None = None
    # Uploaded pictures. On the server this is the media volume (/srv/app/media).
    media_dir: Path = Path("media")

    @field_validator("database_url")
    @classmethod
    def _usable_database_url(cls, value: SecretStr) -> SecretStr:
        """Reject malformed URLs here, because the driver's own errors can quote parts of the password."""
        try:
            host = make_url(value.get_secret_value()).host or ""
        except Exception:
            raise ValueError("DATABASE_URL is not a valid database URL") from None
        if "@" in host:
            raise ValueError("DATABASE_URL is invalid: write '@' in the password as %40")
        return value

    @field_validator("admin_secret_key", mode="before")
    @classmethod
    def _strong_or_absent(cls, value):
        if value in (None, ""):
            return None
        if len(value.get_secret_value() if isinstance(value, SecretStr) else value) < 32:
            raise ValueError("ADMIN_SECRET_KEY must be at least 32 characters")
        return value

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
