"""The admin panel's security rules (docs/launch-plan.md, L1)."""

import re
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import admin as cli
from app import models
from app.config import Settings, get_settings
from app.main import create_app
from app.routers import admin
from app.services import auth

KEY = "test-key-" * 4
# Artificial values for a disposable database.
EMAIL, PASSWORD, SALT = "owner@example.com", "correct horse battery staple", "ab" * 16
SITE = "https://testserver"


def code() -> str:
    step = int(time.time() // auth.TOTP_PERIOD_SECONDS)
    return auth.totp_code(auth.totp_secret(KEY, SALT), step)


def make_client(database_url: str, key: str | None = KEY) -> TestClient:
    app = create_app(Settings(database_url=database_url, site_url=SITE, admin_secret_key=key))
    return TestClient(app, base_url=SITE, follow_redirects=False)


@pytest.fixture
def recovery_codes(db):
    with Session(db) as s:
        return auth.create_account(s, email=EMAIL, password=PASSWORD, totp_salt=SALT, used_step=0)


@pytest.fixture
def client(recovery_codes, test_database_url):
    with make_client(test_database_url) as c:
        yield c


def post(client, path, data=None, origin=SITE, **headers):
    return client.post(path, data=data or {}, headers={"origin": origin, **headers})


def login(client, *, email=EMAIL, password=PASSWORD, value=None, **kwargs):
    data = {"email": email, "password": password, "code": value or code()}
    return post(client, "/admin/login", data, **kwargs)


def csrf_token(client) -> str:
    return re.search(r'name="csrf_token" value="([^"]+)"', client.get("/admin").text).group(1)


def count(engine, model) -> int:
    with Session(engine) as s:
        return s.scalar(select(func.count()).select_from(model))


def test_totp_matches_the_rfc_6238_vectors():
    secret = b"12345678901234567890"
    for moment, expected in [(59, "94287082"), (1111111109, "07081804"), (2000000000, "69279037")]:
        assert auth.totp_code(secret, moment // 30, digits=8) == expected


@pytest.mark.parametrize("path", ["/admin", "/admin/login"])
def test_there_is_no_panel_without_a_key_or_without_an_account(db, test_database_url, path):
    with make_client(test_database_url) as no_account:
        assert no_account.get(path).status_code == 404
    with Session(db) as s:
        auth.create_account(s, email=EMAIL, password=PASSWORD, totp_salt=SALT, used_step=0)
    with make_client(test_database_url, key=None) as no_key:
        assert no_key.get(path).status_code == 404
        assert login(no_key).status_code == 404


def test_a_short_key_is_refused_and_an_empty_one_means_off(test_database_url):
    assert Settings(database_url=test_database_url, admin_secret_key="").admin_secret_key is None
    with pytest.raises(ValueError, match="at least 32"):
        Settings(database_url=test_database_url, admin_secret_key="short")


def test_login_logout_and_the_cookie(client, db):
    response = login(client)
    assert response.status_code == 303 and response.headers["location"] == "/admin"
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("__secure-admin_session=")
    for attribute in ("httponly", "secure", "samesite=strict", "path=/admin"):
        assert attribute in cookie
    token = client.cookies[admin.COOKIE]
    with Session(db) as s:
        assert s.get(models.AdminSession, token) is None  # only the hash is stored
    page = client.get("/admin")
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
    assert page.headers["x-robots-tag"] == "noindex"
    assert "set-cookie" not in client.get("/").headers

    assert post(client, "/admin/logout", {"csrf_token": csrf_token(client)}).status_code == 303
    assert count(db, models.AdminSession) == 0
    client.cookies.set(admin.COOKIE, token)  # a copied cookie is useless after logout
    assert client.get("/admin").status_code == 303


@pytest.mark.parametrize(
    "wrong", [{"email": "other@example.com"}, {"password": "wrong password!"}, {"value": "000000x"}]
)
def test_every_wrong_factor_gives_the_same_answer_and_no_session(client, db, wrong):
    response = login(client, **wrong)
    assert response.status_code == 401 and "email, password or code is not correct" in response.text
    assert "set-cookie" not in response.headers and count(db, models.AdminSession) == 0


def test_a_code_works_once(client):
    value = code()
    assert login(client, value=value).status_code == 303
    assert login(client, value=value).status_code == 401


def test_a_recovery_code_works_once_and_is_stored_hashed(client, db, recovery_codes):
    with Session(db) as s:
        stored = set(s.scalars(select(models.AdminRecoveryCode.code_hash)))
    assert len(stored) == 10 and not any(c.replace("-", "") in stored for c in recovery_codes)
    assert login(client, value=recovery_codes[0].upper()).status_code == 303
    assert login(client, value=recovery_codes[0]).status_code == 401


def test_a_sixth_attempt_is_refused_even_with_correct_details(client, db):
    for _ in range(auth.ATTEMPT_LIMIT):
        assert login(client, password="wrong password!").status_code == 401
    assert login(client).status_code == 429
    with Session(db) as s, s.begin():
        s.execute(update(models.LoginAttempt).values(attempted_at=datetime.now(UTC) - timedelta(minutes=16)))
    assert login(client).status_code == 303
    assert count(db, models.LoginAttempt) == 0


def test_a_successful_login_resets_the_count(client):
    for _ in range(auth.ATTEMPT_LIMIT - 1):
        login(client, password="wrong password!")
    assert login(client).status_code == 303
    assert login(client, password="wrong password!").status_code == 401


def _admin_routes(app):
    def walk(routes):
        for route in routes:
            if isinstance(route, APIRoute):
                yield route
            else:  # FastAPI may keep an included router as a group
                yield from walk(getattr(getattr(route, "original_router", None), "routes", []))

    return [r for r in walk(app.routes) if r.path == "/admin" or r.path.startswith("/admin/")]


def test_every_admin_route_but_login_needs_a_session(client):
    routes = _admin_routes(client.app)
    assert {"/admin", "/admin/logout", "/admin/login"} <= {r.path for r in routes}
    for route in routes:
        if route.path == admin.LOGIN_PATH:
            continue
        for method in route.methods - {"HEAD"}:
            path = re.sub(r"\{[^}]*\}", "1", route.path)
            form = {"content-type": "application/x-www-form-urlencoded", "origin": SITE}
            response = client.request(method, path, headers=form)
            assert response.status_code == 303, (method, path)
            assert response.headers["location"] == admin.LOGIN_PATH


def test_state_changes_from_another_site_or_without_the_token_are_refused(client, db):
    assert login(client, origin="https://evil.example").status_code == 403
    assert login(client, **{"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.post("/admin/login", data={"email": EMAIL}).status_code == 403  # neither header
    assert login(client).status_code == 303
    token = csrf_token(client)
    assert post(client, "/admin/logout", {"x": "1"}).status_code == 403
    assert post(client, "/admin/logout", {"csrf_token": "guess"}).status_code == 403
    foreign = post(client, "/admin/logout", {"csrf_token": token}, origin="https://evil.example")
    assert foreign.status_code == 403
    assert count(db, models.AdminSession) == 1


def test_an_oversized_form_is_refused(client):
    assert login(client, password="x" * (admin.MAX_FORM_BYTES + 1)).status_code == 413


@pytest.mark.parametrize("column", ["last_seen_at", "expires_at"])
def test_an_idle_or_old_session_ends(client, db, column):
    login(client)
    assert client.get("/admin").status_code == 200
    past = datetime.now(UTC) - auth.SESSION_IDLE_LIMIT - timedelta(minutes=1)
    with Session(db) as s, s.begin():
        s.execute(update(models.AdminSession).values({column: past}))
    assert client.get("/admin").status_code == 303


def test_setup_command_saves_only_a_confirmed_account(db, test_database_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setenv("ADMIN_SECRET_KEY", KEY)
    monkeypatch.setattr(cli, "secrets", SimpleNamespace(token_hex=lambda _: SALT))
    monkeypatch.setattr(cli, "getpass", lambda _: PASSWORD)
    answers = iter([EMAIL, "000000x", "000000x", "000000x"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    get_settings.cache_clear()
    try:
        assert cli.main(["setup"]) == 1 and count(db, models.AdminUser) == 0
        answers = iter([EMAIL, code()])
        assert cli.main(["setup"]) == 0 and count(db, models.AdminUser) == 1
        out = capsys.readouterr().out
        assert "otpauth://totp/" in out and PASSWORD not in out
        answers = iter(["no"])
        assert cli.main(["setup"]) == 1
        assert cli.main(["disable"]) == 0 and count(db, models.AdminUser) == 0
    finally:
        get_settings.cache_clear()
