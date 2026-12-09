import pytest
from pydantic import ValidationError

from app.config import Settings
from tests.conftest import UnsafeTestDatabaseError, assert_safe_test_database


def test_database_url_is_required(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_read_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("APP_ENV", "production")
    s = Settings(_env_file=None)
    assert s.database_url == "postgresql+psycopg://u:p@h/db"
    assert s.app_env == "production"
    assert s.db_connect_timeout_seconds == 2


def test_invalid_app_env_rejected(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("APP_ENV", "staging-ish")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+psycopg://u:p@h/portfolio_dev",
        "postgresql+psycopg://u:p@h/portfolio",
        "postgresql+psycopg://u:p@h/postgres",
        "postgresql+psycopg://u:p@h/",
        None,
        "",
    ],
)
def test_guard_refuses_non_test_databases(url):
    with pytest.raises(UnsafeTestDatabaseError):
        assert_safe_test_database(url)


def test_guard_accepts_test_database():
    url = "postgresql+psycopg://u:p@h/portfolio_test"
    assert assert_safe_test_database(url) == url
