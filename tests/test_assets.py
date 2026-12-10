"""How the built stylesheet is served. The real build is checked in the image by scripts/smoke_image.sh;
these tests use a stand-in file, so they do not depend on assets/ having been built."""

import hashlib

import pytest
from fastapi.testclient import TestClient

from app import main, web
from app.config import Settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / "site.css").write_text("body{color:#000}", encoding="utf-8")
    monkeypatch.setattr(main, "ASSETS_DIR", tmp_path)
    monkeypatch.setattr(web, "ASSETS_DIR", tmp_path)
    settings = Settings(database_url="postgresql+psycopg://x:y@127.0.0.1:1/portfolio_test")
    with TestClient(main.create_app(settings)) as c:
        yield c


@pytest.mark.parametrize("method", ["get", "head"])
def test_stylesheet_is_served_as_css_without_the_database(client, method):
    response = getattr(client, method)("/assets/site.css?v=abc")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")
    assert response.text == ("body{color:#000}" if method == "get" else "")


@pytest.mark.parametrize("path", ["/assets/missing.css", "/assets/", "/assets/../app/config.py"])
def test_only_existing_files_in_the_folder_are_served(client, path):
    assert client.get(path).status_code == 404


def test_stylesheet_version_follows_its_content(client):
    assert web.asset_version() == hashlib.sha256(b"body{color:#000}").hexdigest()[:12]
