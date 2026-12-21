import html
import re
import struct

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import models
from app.config import Settings
from app.main import create_app
from app.seed import DEFAULT_SEED_FILE, load_seed_file, run_seed
from app.web import APP_DIR

ORIGIN = "https://portfolio.example"
PATHS = ["/", "/about", "/projects", "/contact", "/projects/pokemon", "/projects/routewise"]


@pytest.fixture
def site(db, test_database_url):
    run_seed(db, load_seed_file(DEFAULT_SEED_FILE))
    settings = Settings(database_url=test_database_url, site_url=ORIGIN)
    with TestClient(create_app(settings)) as client:
        yield client, db


def tags(text):
    """Meta properties and names, plus the title and canonical URL."""
    found = {
        k: html.unescape(v)
        for k, v in re.findall(r'<meta (?:property|name)="([^"]+)" content="([^"]*)">', text)
    }
    found["title"] = html.unescape(re.search(r"<title>(.*?)</title>", text).group(1))
    canonical = re.search(r'<link rel="canonical" href="([^"]*)">', text)
    found["canonical"] = canonical.group(1) if canonical else None
    return found


def add_slot(engine, key, value):
    with Session(engine) as session, session.begin():
        session.merge(models.ContentSlot(key=key, value=value))


@pytest.mark.parametrize("path", PATHS)
def test_every_page_has_complete_metadata(site, path):
    client, _ = site
    found = tags(client.get(path + "?utm=x", headers={"host": "evil.example"}).text)
    assert found["title"] and found["description"] and found["og:title"] == found["title"]
    assert found["og:description"] == found["description"]
    assert found["canonical"] == found["og:url"] == ORIGIN + path
    assert found["og:image"] == f"{ORIGIN}/static/og-image.png" and found["og:image:alt"]
    assert found["og:type"] == "website" and found["og:site_name"] == "BackEndChris"
    assert "robots" not in found


def test_titles_are_distinct_and_built_from_content(site):
    client, _ = site
    titles = [tags(client.get(p).text)["title"] for p in PATHS]
    assert len(set(titles)) == len(titles)
    assert titles[0] == "BackEndChris | Backend developer"
    assert tags(client.get("/projects/pokemon").text)["description"].startswith("A REST API")


def test_slots_override_metadata_and_are_escaped(site):
    client, engine = site
    add_slot(engine, "seo_about_title", 'My "own" <title> {x}')
    add_slot(engine, "seo_about_description", "Line one\n\nline two")
    add_slot(engine, "seo_project_pokemon_description", "Case {study}")
    add_slot(engine, "seo_image", "/static/custom.png")
    page = client.get("/about").text
    found = tags(page)
    assert found["title"] == 'My "own" <title> {x}' and "<title> {x}</title>" not in page
    assert found["description"] == "Line one line two"
    assert found["og:image"] == f"{ORIGIN}/static/custom.png" and "og:image:width" not in found
    assert tags(client.get("/projects/pokemon").text)["description"] == "Case {study}"
    add_slot(engine, "seo_image", "https://tracker.example/pixel.png")
    assert tags(client.get("/about").text)["og:image"] == f"{ORIGIN}/static/og-image.png"


def test_error_pages_are_not_indexed(site):
    client, _ = site
    found = tags(client.get("/nope").text)
    assert found["robots"] == "noindex" and found["canonical"] is None


def test_sitemap_lists_public_pages_and_case_studies_only(site):
    client, _ = site
    response = client.get("/sitemap.xml")
    assert response.headers["content-type"].startswith("application/xml")
    assert sorted(re.findall(r"<loc>(.*?)</loc>", response.text)) == sorted(ORIGIN + p for p in PATHS)


def test_robots_points_to_the_sitemap(site):
    client, _ = site
    response = client.get("/robots.txt")
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text == f"User-agent: *\nAllow: /\n\nSitemap: {ORIGIN}/sitemap.xml\n"


def test_share_image_is_served_at_the_advertised_size(site):
    client, _ = site
    response = client.get("/static/og-image.png")
    assert response.status_code == 200 and response.headers["content-type"] == "image/png"
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", response.content[16:24]) == (1200, 630)
    assert (APP_DIR / "static" / "og-image.png").stat().st_size < 200_000


def test_every_english_page_links_to_the_english_legal_pages_served_by_the_proxy(site):
    client, _ = site
    for path in PATHS + ["/nope"]:
        text = client.get(path).text
        assert '<a href="/legal-notice"' in text and "Legal notice</a>" in text, path
        assert '<a href="/privacy-policy"' in text and "Privacy policy</a>" in text, path
        assert 'href="/impressum"' not in text and 'href="/datenschutz"' not in text, path


@pytest.mark.parametrize("path", ["/privacy", "/privacy/"])
@pytest.mark.parametrize("method", ["get", "head"])
def test_privacy_is_a_permanent_redirect_to_the_english_privacy_policy(site, path, method):
    client, _ = site
    response = getattr(client, method)(path, headers={"host": "evil.example"}, follow_redirects=False)
    assert response.status_code == 308 and response.headers["location"] in ("/privacy-policy", "/privacy")
    assert "set-cookie" not in response.headers
    followed = getattr(client, method)(path, follow_redirects=True)
    assert followed.url.path == "/privacy-policy"  # the app itself has no such page; the proxy serves it


def test_the_app_holds_no_legal_text_of_its_own(site):
    """Legal facts live with the proxy so that qualification data and real data can never mix in this app."""
    client, _ = site
    for legal in ("/datenschutz", "/impressum", "/privacy-policy", "/legal-notice"):
        assert client.get(legal).status_code == 404, legal
    sitemap = client.get("/sitemap.xml").text
    for legal in ("/privacy", "/impressum", "/datenschutz", "/legal-notice"):
        assert legal not in sitemap, legal
    for path in PATHS:
        assert "legal_controller" not in client.get(path).text


@pytest.mark.parametrize("slug", ["a-b", "a_b", "a" * 64])
def test_project_overrides_work_for_every_valid_slug(site, slug):
    client, engine = site
    with Session(engine) as s, s.begin():
        s.add(models.Project(slug=slug, title="T", summary="S", problem="P"))
    add_slot(engine, f"seo_project_{slug}_description", f"Override for {slug}")
    assert tags(client.get(f"/projects/{slug}").text)["description"] == f"Override for {slug}"


def test_similar_slugs_do_not_share_an_override(site):
    client, engine = site
    with Session(engine) as s, s.begin():
        for slug in ("a-b", "a_b"):
            s.add(models.Project(slug=slug, title=slug, summary=f"Summary {slug}", problem="P"))
    add_slot(engine, "seo_project_a_b_description", "Only for a_b")
    assert tags(client.get("/projects/a-b").text)["description"] == "Summary a-b"
