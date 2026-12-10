import pytest
from fastapi.testclient import TestClient

from app import headers
from app.config import Settings
from app.main import create_app
from app.seed import DEFAULT_SEED_FILE, load_seed_file, run_seed


@pytest.fixture
def client(db, test_database_url):
    run_seed(db, load_seed_file(DEFAULT_SEED_FILE))
    with TestClient(create_app(Settings(database_url=test_database_url))) as c:
        yield c


def assert_secured(response):
    for name, value in headers.SECURITY_HEADERS.items():
        assert response.headers.get_list(name) == [value], name


@pytest.mark.parametrize(
    "path",
    ["/", "/about", "/projects/pokemon", "/robots.txt", "/sitemap.xml", "/static/og-image.png", "/nope"],
)
def test_every_response_carries_the_security_headers(client, path):
    assert_secured(client.get(path))


def test_policy_allows_no_scripts_and_no_framing():
    policy = headers.SECURITY_HEADERS["Content-Security-Policy"]
    assert "default-src 'none'" in policy and "frame-ancestors 'none'" in policy
    assert "script-src" not in policy and "unsafe" not in policy and "http" not in policy


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/", "no-cache"),
        ("/sitemap.xml", "no-cache"),
        ("/nope", "no-store"),
        ("/health", "no-store"),
        ("/ready", "no-store"),
        ("/static/og-image.png", "public, max-age=86400"),
    ],
)
def test_cache_policy(client, path, expected):
    assert client.get(path).headers["cache-control"] == expected


def test_only_the_current_stylesheet_version_is_cached_for_good():
    current = f"v={headers._VERSION}".encode()
    assert headers.cache_control("/assets/site.css", current, 200) == headers.FOREVER
    assert headers.cache_control("/assets/site.css", b"v=another", 200) == "no-cache"
    assert headers.cache_control("/assets/site.css", b"", 200) == "no-cache"
    assert headers.cache_control("/assets/site.css", current, 404) == "no-store"


def test_error_pages_produced_outside_the_middleware_are_secured_too(client, monkeypatch):
    def broken(_):
        raise RuntimeError("boom")

    monkeypatch.setattr("app.services.content.get_slots", broken)
    with TestClient(client.app, raise_server_exceptions=False) as quiet:
        response = quiet.get("/")
    assert response.status_code == 500 and response.headers["cache-control"] == "no-store"
    assert_secured(response)
