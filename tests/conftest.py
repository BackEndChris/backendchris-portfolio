"""Shared fixtures.

Database safety: tests only ever connect to the database named by TEST_DATABASE_URL, and only if its
name contains "_test". Two independent guards protect other data:

1. Before any connection, the URL is checked (name contains "_test", no query parameters that could
   redirect the connection elsewhere).
2. Before any destructive statement, the connected server is asked for current_database(), which must
   also contain "_test".

If the disposable test database does not exist yet it is created via the server's maintenance database.
Only the test database's own schema is ever dropped.
"""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parent.parent


class UnsafeTestDatabaseError(RuntimeError):
    pass


def assert_safe_test_database(url: str | None) -> str:
    if not url:
        raise UnsafeTestDatabaseError("TEST_DATABASE_URL is not set; refusing to run database tests.")
    parsed = make_url(url)
    name = parsed.database or ""
    if "_test" not in name:
        raise UnsafeTestDatabaseError(
            f"Refusing to run: database name {name!r} does not contain '_test'. "
            "Tests must use a disposable test database."
        )
    if parsed.query:
        raise UnsafeTestDatabaseError(
            "Refusing to run: TEST_DATABASE_URL must not have query parameters "
            "(they can override the target)."
        )
    return url


def reset_test_schema(engine: Engine) -> None:
    """Drop everything in the test database, after confirming that is what we are connected to."""
    with engine.begin() as conn:
        current = conn.execute(text("SELECT current_database()")).scalar_one()
        if "_test" not in current:
            raise UnsafeTestDatabaseError(
                f"Connected to {current!r}, not a test database. Nothing was changed."
            )
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


def alembic_config(database_url: str) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url
    config.attributes["configure_logging"] = False
    return config


def migrate(database_url: str, revision: str = "head") -> None:
    command.upgrade(alembic_config(database_url), revision)


def _ensure_test_database_exists(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": target.database}
            )
            if exists.scalar() is None:
                conn.execute(text(f'CREATE DATABASE "{target.database}"'))  # name validated by the guard
    finally:
        admin.dispose()


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch):
    """Tests see only what they set, never the developer's .env.

    The session-scoped URL fixture below is created before this one runs, so it can still read
    TEST_DATABASE_URL from .env.
    """
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for name in ("APP_ENV", "SITE_URL", "DB_CONNECT_TIMEOUT_SECONDS", "ADMIN_SECRET_KEY", "MEDIA_DIR"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(scope="session")
def test_database_url() -> str:
    configured = Settings(database_url="postgresql+psycopg://unused@localhost/unused").test_database_url
    url = assert_safe_test_database(configured.get_secret_value() if configured else None)
    _ensure_test_database_exists(url)
    return url


@pytest.fixture
def empty_db(test_database_url):
    engine = create_engine(test_database_url)
    reset_test_schema(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db(empty_db, test_database_url):
    """A freshly migrated test database (built by the real migrations, not by create_all)."""
    migrate(test_database_url)
    return empty_db


@pytest.fixture
def client(test_database_url):
    from fastapi.testclient import TestClient

    settings = Settings(database_url=test_database_url, test_database_url=test_database_url)
    with TestClient(create_app(settings)) as c:
        yield c
