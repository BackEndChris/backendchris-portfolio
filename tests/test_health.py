from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_is_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_ok_when_database_reachable(client):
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
