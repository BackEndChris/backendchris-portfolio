import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import Settings
from app.main import create_app
from tests.conftest import migrate


def test_health_is_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_ok_when_database_reachable(db, client):
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ready"}


def _app_with_unreachable_db() -> TestClient:
    # Port 1 on loopback refuses connections immediately; this models "database down".
    settings = Settings(
        database_url="postgresql+psycopg://x:y@127.0.0.1:1/portfolio_test", db_connect_timeout_seconds=1
    )
    return TestClient(create_app(settings))


def test_ready_is_503_when_database_down_and_hides_details():
    with _app_with_unreachable_db() as c:
        r = c.get("/ready")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable"}
    assert "127.0.0.1" not in r.text and "psycopg" not in r.text


def test_health_stays_ok_when_database_down():
    with _app_with_unreachable_db() as c:
        assert c.get("/health").status_code == 200


def test_no_public_api_docs():
    with _app_with_unreachable_db() as c:
        assert c.get("/docs").status_code == 404
        assert c.get("/openapi.json").status_code == 404


@pytest.fixture
def ready_status(empty_db, test_database_url):
    with TestClient(create_app(Settings(database_url=test_database_url))) as c:
        yield empty_db, lambda: c.get("/ready").status_code


def run_sql(engine, statement):
    with engine.begin() as conn:
        conn.execute(text(statement))


def test_not_ready_until_the_database_is_migrated(ready_status, test_database_url):
    _, status = ready_status
    assert status() == 503
    migrate(test_database_url, "0001")
    assert status() == 503  # this version needs the wider slot keys of 0002
    migrate(test_database_url)
    assert status() == 200


def test_newer_schema_stays_ready_so_that_rollback_works(ready_status, test_database_url):
    engine, status = ready_status
    migrate(test_database_url)
    run_sql(engine, "CREATE TABLE from_a_newer_release (id int)")
    run_sql(engine, "ALTER TABLE project ADD COLUMN added_later text")
    run_sql(engine, "UPDATE alembic_version SET version_num = '9999'")
    assert status() == 200


@pytest.mark.parametrize("statement", ["ALTER TABLE project DROP COLUMN image", "DROP TABLE education"])
def test_missing_column_or_table_is_not_ready(ready_status, test_database_url, statement):
    engine, status = ready_status
    migrate(test_database_url)
    run_sql(engine, statement)
    assert status() == 503


def test_probes_answer_head(db, client):
    assert client.head("/health").status_code == 200
    assert client.head("/ready").status_code == 200
