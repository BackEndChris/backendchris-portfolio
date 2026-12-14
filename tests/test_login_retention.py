"""Login attempt addresses are deleted on time, whether or not anyone logs in (decision 0007)."""

import time
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.config import Settings
from app.main import create_app
from app.services import auth


def add(db, address: str, age: timedelta) -> None:
    with Session(db) as s, s.begin():
        s.add(models.LoginAttempt(address=address, attempted_at=datetime.now(UTC) - age))


def addresses(db) -> set[str]:
    with Session(db) as s:
        return set(s.scalars(select(models.LoginAttempt.address)))


def wait_until(condition) -> bool:
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.05)
    return condition()


def test_only_attempts_outside_the_window_are_deleted(db):
    add(db, "old", auth.ATTEMPT_WINDOW + timedelta(seconds=5))
    add(db, "recent", auth.ATTEMPT_WINDOW - timedelta(minutes=1))
    with Session(db) as s:
        auth.purge_expired_attempts(s)
    assert addresses(db) == {"recent"}


def test_the_running_app_deletes_them_at_start_and_again_later(db, test_database_url, monkeypatch):
    monkeypatch.setattr(auth, "PURGE_INTERVAL", timedelta(milliseconds=50))
    add(db, "left-over", timedelta(hours=2))
    with TestClient(create_app(Settings(database_url=test_database_url))):
        assert wait_until(lambda: not addresses(db))
        add(db, "added-while-running", timedelta(hours=2))
        assert wait_until(lambda: not addresses(db))


def test_a_failed_cleanup_is_retried_soon(db, test_database_url, monkeypatch):
    real, calls = auth.purge_expired_attempts, []

    def fails_once(session):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("database not there yet")
        real(session)

    monkeypatch.setattr(auth, "purge_expired_attempts", fails_once)
    monkeypatch.setattr(auth, "PURGE_RETRY", timedelta(milliseconds=50))
    add(db, "left-over", timedelta(hours=2))
    with TestClient(create_app(Settings(database_url=test_database_url))):
        assert wait_until(lambda: not addresses(db))


def test_retention_stays_within_the_documented_limit():
    assert auth.ATTEMPT_WINDOW + auth.PURGE_INTERVAL <= timedelta(minutes=75)


def test_backup_dumps_leave_the_addresses_out():
    from tests.test_deploy_config import DEPLOY

    assert "--exclude-table-data=login_attempt" in DEPLOY
