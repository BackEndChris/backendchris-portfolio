"""Shared fixtures.

Database safety: tests only ever connect to the database named by TEST_DATABASE_URL, and only if its
name contains "_test". The guard runs before any connection is made, so a mistaken URL pointing at the
development or production database makes the suite fail loudly instead of touching that data.
If the disposable test database does not exist yet it is created (via the server's maintenance
database); nothing is ever dropped or modified in any other database.
"""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.config import Settings
from app.main import create_app


class UnsafeTestDatabaseError(RuntimeError):
    pass


def assert_safe_test_database(url: str | None) -> str:
    if not url:
        raise UnsafeTestDatabaseError("TEST_DATABASE_URL is not set; refusing to run database tests.")
    name = make_url(url).database or ""
    if "_test" not in name:
        raise UnsafeTestDatabaseError(
            f"Refusing to run: database name {name!r} does not contain '_test'. "
            "Tests must use a disposable test database."
        )
    return url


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


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = assert_safe_test_database(Settings(database_url="unused").test_database_url)
    _ensure_test_database_exists(url)
    return url


@pytest.fixture
def client(test_database_url):
    from fastapi.testclient import TestClient

    settings = Settings(database_url=test_database_url, test_database_url=test_database_url)
    with TestClient(create_app(settings)) as c:
        yield c
