import re
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app import models
from app.config import Settings
from app.main import create_app
from app.seed import DEFAULT_SEED_FILE, load_seed_file, run_seed
from app.web import APP_DIR, is_email, is_web_url, items_list, paragraphs

PAGES = ["/", "/about", "/projects", "/projects/pokemon", "/projects/routewise", "/contact"]


@pytest.fixture
def site(db, test_database_url):
    """The app on a freshly migrated test database holding the committed seed content."""
    run_seed(db, load_seed_file(DEFAULT_SEED_FILE))
    with TestClient(create_app(Settings(database_url=test_database_url))) as client:
        yield client, db


def change(engine, model, where, **values):
    with Session(engine) as session, session.begin():
        session.execute(update(model).where(where).values(**values))


def set_slot(engine, key, value):
    change(engine, models.ContentSlot, models.ContentSlot.key == key, value=value)


@pytest.mark.parametrize("path", PAGES)
def test_page_renders_with_no_unfinished_controls_cookies_or_third_party_assets(site, path):
    client, _ = site
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    # CV requests and demos arrive after launch; nothing may point at them until they work.
    assert not re.search(r"Request my CV|#cv|/demo|open soon", response.text)
    assert "set-cookie" not in response.headers
    markup = re.sub(r'<link rel="canonical"[^>]*>', "", response.text)  # an address, not a download
    loaded = re.findall(r'<(?:link|script|img|iframe|source)\b[^>]*?\b(?:href|src)="([^"]*)"', markup)
    assert loaded and all(url.startswith(("/", "data:")) and not url.startswith("//") for url in loaded)
    assert "<script" not in response.text
    assert "Try it live" not in response.text


def test_content_comes_from_the_database(site):
    client, engine = site
    assert "BackEndChris" in client.get("/").text
    set_slot(engine, "headline", "Edited headline")
    assert "Edited headline" in client.get("/").text


def test_about_shows_skills_experience_and_education(site):
    client, engine = site
    assert "[PLACEHOLDER] Experience has not been added yet." in client.get("/about").text
    with Session(engine) as s, s.begin():
        s.add(
            models.Experience(title="Role", org="Company", start_date="2020-01-01", description="Did a thing")
        )
        s.add(
            models.Education(title="Course", school="School", start_date="2018-09-01", end_date="2019-06-01")
        )
    text = client.get("/about").text
    assert "Role, Company" in text and "Jan 2020 – present" in text and "Did a thing" in text
    assert "Course, School" in text and "Sep 2018 – Jun 2019" in text
    assert "[PLACEHOLDER] Skill" in text


def test_case_study_has_every_section(site):
    client, _ = site
    text = client.get("/projects/pokemon").text
    for label in [
        "Problem",
        "Architecture",
        "Technical decisions",
        "Challenges",
        "Trade-offs",
        "Testing",
        "Lessons learned",
    ]:
        assert f"<h2>{label}</h2>" in text
    assert "https://github.com/BackEndChris/pokemon_api" in text


def test_private_repository_is_not_linked(site):
    client, _ = site
    assert "Source on GitHub" not in client.get("/projects/routewise").text


def test_card_only_project_has_no_detail_page_and_links_out_only_when_set(site):
    client, engine = site
    listing = client.get("/projects").text
    assert "LARP Finance" in listing and 'href="/projects/larp-finance"' not in listing
    assert "Visit LARP Finance" not in listing
    assert client.get("/projects/larp-finance").status_code == 404
    change(engine, models.Project, models.Project.slug == "larp-finance", external_url="https://larp.example")
    assert 'href="https://larp.example">Visit LARP Finance</a>' in client.get("/projects").text


def test_stored_text_is_escaped(site):
    client, engine = site
    set_slot(engine, "intro", '<script>alert("x")</script>')
    text = client.get("/").text
    assert "<script>" not in text and "&lt;script&gt;" in text


def test_only_https_links_and_real_emails_become_clickable(site):
    client, engine = site
    assert "mailto:" not in client.get("/contact").text  # placeholder stays plain text
    set_slot(engine, "linkedin_url", "javascript:alert(1)")
    set_slot(engine, "contact_email", "someone@example.com")
    text = client.get("/contact").text
    assert 'href="javascript:' not in text
    assert 'href="mailto:someone@example.com"' in text


@pytest.mark.parametrize("path", ["/nope", "/projects/nope", "/projects/Bad%20Slug"])
def test_unknown_pages_show_a_friendly_404(site, path):
    client, _ = site
    response = client.get(path)
    assert response.status_code == 404
    assert "Page not found" in response.text and 'href="/contact"' in response.text


def test_database_down_shows_503_page_without_details():
    settings = Settings(
        database_url="postgresql+psycopg://x:y@127.0.0.1:1/portfolio_test", db_connect_timeout_seconds=1
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/")
    assert response.status_code == 503
    assert "Temporarily unavailable" in response.text and 'href="/contact"' in response.text
    assert "psycopg" not in response.text and "127.0.0.1" not in response.text


def test_unexpected_error_shows_500_page_without_details(site, monkeypatch):
    def broken(_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr("app.services.content.get_slots", broken)
    client, engine = site
    with TestClient(client.app, raise_server_exceptions=False) as quiet:
        response = quiet.get("/")
    assert response.status_code == 500
    assert "Something went wrong" in response.text and "secret detail" not in response.text


def test_helpers():
    assert paragraphs("a\r\n\r\nb\n\n\n") == ["a", "b"]
    assert is_web_url("https://example.com") and not is_web_url("http://example.com") and not is_web_url(None)
    assert is_email("a@example.com") and not is_email("[PLACEHOLDER] Contact email")


def test_home_links_to_case_studies_where_they_exist(site):
    client, _ = site
    text = client.get("/").text
    assert 'href="/projects/pokemon"' in text and 'href="/projects/routewise"' in text
    assert 'href="/projects/larp-finance"' not in text


def test_home_hero_and_project_columns(site):
    client, _ = site
    text = client.get("/").text
    assert ">[PLACEHOLDER]</div>" in text and "<img" not in text
    assert re.search(r'<a href="/projects"[^>]*>View my projects <span', text)
    assert re.search(r'<a href="/about"[^>]*>About me</a>', text)
    for title in ["Pokémon API", "RouteWise", "LARP Finance"]:
        assert re.search(rf"<h3[^>]*>(<a [^>]*>)?{title}", text)
    assert "httpx<span" in text and "Read the case study" not in text
    assert re.search(r"<h1[^>]*>\[PLACEHOLDER\] Your headline", text)
    assert "BackEndChris — Backend developer</figcaption>" in text


def production_client(test_database_url):
    settings = Settings(
        database_url=test_database_url, app_env="production", site_url="https://portfolio.example"
    )
    return TestClient(create_app(settings))


def test_production_hides_empty_sections_and_the_missing_photo(site, test_database_url):
    _, engine = site
    with production_client(test_database_url) as client:
        about = client.get("/about").text
        assert "<h2>Experience</h2>" not in about and "<h2>Education</h2>" not in about
        assert "<h2>Biography</h2>" in about and "<h2>Skills</h2>" in about
        home = client.get("/").text
        assert "<figure" not in home and "md:grid-cols-[38%" not in home and "View my projects" in home
        assert "lg:grid-cols-2" in home  # the text takes the two columns instead
        with Session(engine) as s, s.begin():
            s.add(models.Experience(title="Role", org="Company", start_date="2020-01-01"))
            s.add(models.ContentSlot(key="photo", value="/static/photo.jpg"))
        assert "<h2>Experience</h2>" in client.get("/about").text
        with_photo = client.get("/").text
        assert '<img src="/static/photo.jpg"' in with_photo
        assert "md:grid-cols-[38%" in with_photo and "lg:grid-cols-2" not in with_photo


def test_default_descriptions_only_promise_what_exists(site):
    client, engine = site

    def description(path):
        return re.search(r'<meta name="description" content="([^"]*)">', client.get(path).text).group(1)

    assert description("/about") == "About BackEndChris, Backend developer: skills."
    with Session(engine) as s, s.begin():
        s.execute(delete(models.Skill))
        s.execute(delete(models.Project))
    assert description("/about") == "About BackEndChris, Backend developer."
    assert description("/") == "BackEndChris, Backend developer."
    assert description("/projects") == "Projects by BackEndChris."


def test_titles_have_no_dangling_separator_without_a_role(site):
    client, engine = site
    with Session(engine) as s, s.begin():
        s.delete(s.get(models.ContentSlot, "role"))
    assert "<title>BackEndChris</title>" in client.get("/").text


def test_braces_in_content_are_shown_literally(site):
    client, engine = site
    change(engine, models.Project, models.Project.slug == "pokemon", title="A {name} {x", summary="{role}")
    text = client.get("/projects/pokemon").text
    assert "<title>A {name} {x | BackEndChris</title>" in text and 'content="{role}"' in text


@pytest.mark.parametrize("path", PAGES + ["/robots.txt", "/sitemap.xml"])
def test_head_is_answered_like_get(site, path):
    client, _ = site
    assert client.head(path).status_code == client.get(path).status_code == 200


def test_trailing_slash_redirects_permanently_and_relatively(site):
    client, _ = site
    response = client.get("/projects/pokemon/?a=1", headers={"host": "evil.example"}, follow_redirects=False)
    assert response.status_code == 308
    assert response.headers["location"] == "/projects/pokemon?a=1"


@pytest.mark.parametrize("path", ["//evil.example/", "/%5Cevil.example/", "/%2F%2Fevil.example/"])
def test_trailing_slash_redirect_cannot_leave_the_site(site, path):
    client, _ = site
    response = client.get("http://testserver" + path, follow_redirects=False)
    assert response.status_code == 308
    location = response.headers["location"]
    assert location.startswith("/") and not location.startswith(("//", "/\\"))


@pytest.mark.parametrize("path", ["/static/", "/nope/"])  # assets/ is a build output
def test_trailing_slash_on_an_unknown_address_ends_in_a_404_without_a_loop(site, path):
    client, _ = site
    assert client.get(path).status_code == 404


def test_demo_address_is_reserved_and_case_study_keeps_its_address(site):
    client, _ = site
    assert client.get("/projects/pokemon").status_code == 200
    assert client.get("/projects/pokemon/demo").status_code == 404


def test_project_grid_uses_position_rules_for_any_number_of_projects(site):
    """A guard only: the layout itself is checked in a browser (docs/reviews), not here."""
    client, _ = site
    for path in ["/", "/projects"]:
        text = client.get(path).text
        assert 'class="project-grid"' in text and "lg:divide-x" not in text
    css = (APP_DIR.parent / "styles" / "input.css").read_text(encoding="utf-8")
    assert "nth-child(3n + 1)" in css and "nth-child(n + 4)" in css


def test_photo_slot_replaces_the_placeholder_and_removal_restores_it(site):
    client, engine = site
    with Session(engine) as s, s.begin():
        s.add(models.ContentSlot(key="photo", value="/static/photo.jpg"))
    text = client.get("/").text
    assert '<img src="/static/photo.jpg"' in text and ">[PLACEHOLDER]</div>" not in text
    with Session(engine) as s, s.begin():
        s.delete(s.get(models.ContentSlot, "photo"))
    assert ">[PLACEHOLDER]</div>" in client.get("/").text


def test_display_name_comes_from_the_database(site):
    client, engine = site
    set_slot(engine, "name", "Another Name")
    text = client.get("/about").text
    assert "About | Another Name" in text and ">Another Name</a>" in text


def test_footer_and_stack_items(site):
    client, _ = site
    text = client.get("/contact").text
    assert f"© {date.today().year} BackEndChris. All rights reserved." in text
    assert "<span>Backend developer</span>" in text
    assert items_list(" a, b ,, c ") == ["a", "b", "c"]
