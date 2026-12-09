import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.config import Settings
from tests.conftest import UnsafeTestDatabaseError, assert_safe_test_database, reset_test_schema


def test_database_url_is_required(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_read_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SITE_URL", "https://example.com/")
    s = Settings(_env_file=None)
    assert s.site_url == "https://example.com"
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


def test_guard_refuses_query_parameters_that_could_redirect():
    with pytest.raises(UnsafeTestDatabaseError):
        assert_safe_test_database("postgresql+psycopg://u:p@h/portfolio_test?dbname=portfolio_dev")


def test_reset_refuses_a_database_that_is_not_a_test_database(test_database_url):
    """Second guard: even with an engine pointing elsewhere, nothing is dropped."""
    engine = create_engine(make_url(test_database_url).set(database="postgres"))
    try:
        with pytest.raises(UnsafeTestDatabaseError, match="Nothing was changed"):
            reset_test_schema(engine)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT to_regnamespace('public') IS NOT NULL")).scalar()
    finally:
        engine.dispose()


@pytest.mark.parametrize("site_url", [None, "http://example.com"])
def test_production_requires_an_https_site_url(monkeypatch, site_url):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SITE_URL", raising=False)
    if site_url:
        monkeypatch.setenv("SITE_URL", site_url)
    with pytest.raises(ValidationError, match="SITE_URL"):
        Settings(_env_file=None)


@pytest.mark.parametrize("site_url", ["example.com", "https://example.com/path", "https://a b.com"])
def test_site_url_must_be_an_origin(site_url):
    with pytest.raises(ValidationError, match="SITE_URL"):
        Settings(_env_file=None, database_url="x", site_url=site_url)
