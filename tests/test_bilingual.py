"""The German site: addresses, text, fallback rules, search-engine signals (decision 0009)."""

import re
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import i18n, models
from app.config import Settings
from app.main import create_app
from app.seed import DEFAULT_SEED_FILE, load_seed_file, run_seed
from app.services import content, translation

SITE = "https://example.test"
SLOT_KEYS = ("role", "headline", "intro", "bio", "projects_intro")
PAGES = ["/", "/about", "/projects", "/projects/pokemon", "/projects/routewise", "/contact"]


def german(path: str) -> str:
    return i18n.with_prefix(path, "de")


def translate(engine, *, projects=True) -> None:
    """Complete German content for everything the seed and a few added entries show."""
    with Session(engine) as s, s.begin():
        for key in SLOT_KEYS:
            s.add(models.ContentSlot(key=f"{key}_de", value=f"Deutsch {key}"))
        s.merge(models.ContentSlot(key="contact_email", value="contact@example.com"))
        for skill in s.scalars(select(models.Skill)):
            skill.category_de = "Deutsche Kategorie"
        s.add(
            models.Experience(
                title="Developer",
                org="Acme",
                start_date=date(2020, 3, 1),
                description="Built things.",
                title_de="Entwickler",
                description_de="Hat Dinge gebaut.",
            )
        )
        s.add(models.Education(title="BSc", school="Uni", start_date=date(2016, 9, 1), title_de="Bachelor"))
        if projects:
            for project in s.scalars(select(models.Project)):
                project.summary_de = f"Deutsch {project.slug}"
                for field, _ in content.CASE_STUDY_SECTIONS:
                    if getattr(project, field).strip():
                        setattr(project, f"{field}_de", f"Deutsch {field}")


@pytest.fixture
def site(db, test_database_url):
    """Seeded content, fully translated, in production mode, as it would be published."""
    run_seed(db, load_seed_file(DEFAULT_SEED_FILE))
    translate(db)
    settings = Settings(database_url=test_database_url, site_url=SITE, app_env="production")
    with TestClient(create_app(settings), base_url=SITE) as client:
        yield client, db


def change(engine, statement) -> None:
    with Session(engine) as s, s.begin():
        statement(s)


def head(html: str) -> str:
    return html.split("</head>")[0]


def alternates(html: str) -> dict[str, str]:
    found = re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', head(html))
    return dict(found)


@pytest.mark.parametrize("path", PAGES)
def test_every_page_exists_in_german_with_the_right_language(site, path):
    client, _ = site
    response = client.get(german(path))
    assert response.status_code == 200
    assert '<html lang="de">' in response.text and response.headers["content-language"] == "de"
    assert (
        client.get(path).headers["content-language"] == "en" and '<html lang="en">' in client.get(path).text
    )
    assert "set-cookie" not in response.headers
    assert "x-robots-tag" not in response.headers and 'name="robots"' not in head(response.text)


def test_no_english_interface_text_is_left_on_a_german_page(site):
    client, _ = site
    same = {"contact.linkedin", "contact.github", "section.problem", "seo.home.plain", "seo.home.title"}
    english = [
        en
        for key, (en, de) in i18n.STRINGS.items()
        if en != de and key not in same and "{" not in en and not key.startswith("error.") and len(en) > 3
    ]
    for path in PAGES:
        text = client.get(german(path)).text
        for phrase in english:
            assert phrase not in text, f"{phrase!r} on {german(path)}"
    home = client.get("/de").text
    assert "Meine Projekte ansehen" in home and "Über mich" in home and "Deutsch headline" in home
    assert 'aria-label="Hauptnavigation"' in home and "Alle Rechte vorbehalten" in home


def test_english_pages_keep_their_addresses_and_links(site):
    client, _ = site
    home = client.get("/").text
    for target in ("/about", "/projects", "/contact"):
        assert f'<a href="{target}"' in home
    assert 'href="/de/' not in re.sub(r"<li.*?language.*?</ul>", "", home, flags=re.S).replace(
        "/de/about", ""
    )


def test_german_links_stay_in_german_and_legal_links_follow_the_language(site):
    client, _ = site
    html = client.get("/de/projects").text
    assert 'href="/de/projects/pokemon"' in html and 'href="/de"' in html and 'href="/de/about"' in html
    assert '<a href="/impressum"' in html and "Impressum</a>" in html
    assert '<a href="/datenschutz"' in html and "Datenschutz</a>" in html
    assert 'href="/legal-notice"' not in html and 'href="/privacy-policy"' not in html
    assert 'href="/projects/pokemon"' not in html


@pytest.mark.parametrize("path", ["/de", "/de/about", "/de/projects", "/de/contact", "/de/nope"])
def test_every_german_page_and_error_page_has_the_german_legal_footer(site, path):
    client, _ = site
    html = client.get(path).text
    assert '<a href="/impressum"' in html and '<a href="/datenschutz"' in html, path
    assert "Legal notice" not in html and "Privacy policy" not in html, path


@pytest.mark.parametrize("path", PAGES)
def test_the_language_switch_keeps_the_page(site, path):
    client, _ = site
    for here, other in (("en", "de"), ("de", "en")):
        start = path if here == "en" else german(path)
        html = client.get(start).text
        target = path if other == "en" else german(path)
        assert f'<a href="{target}" lang="{other}" hreflang="{other}"' in html
        assert 'aria-current="true">' in html
        assert client.get(target).status_code == 200


def test_complete_pages_point_at_each_other_with_hreflang(site):
    client, _ = site
    for path in PAGES:
        en, de = client.get(path).text, client.get(german(path)).text
        expected = {"en": SITE + path, "de": SITE + german(path), "x-default": SITE + path}
        assert alternates(en) == alternates(de) == expected
        assert f'<link rel="canonical" href="{SITE + path}">' in en
        assert f'<link rel="canonical" href="{SITE + german(path)}">' in de
        assert 'property="og:locale" content="en_US"' in en and 'property="og:locale" content="de_DE"' in de


def test_the_sitemap_lists_both_languages_with_alternates(site):
    client, _ = site
    xml = client.get("/sitemap.xml").text
    for path in PAGES:
        assert f"<loc>{SITE + path}</loc>" in xml and f"<loc>{SITE + german(path)}</loc>" in xml
    assert xml.count('hreflang="de"') == xml.count("<url>") and 'hreflang="x-default"' in xml
    assert 'xmlns:xhtml="http://www.w3.org/1999/xhtml"' in xml


def test_titles_descriptions_and_dates_are_german(site):
    client, db = site
    assert "<title>BackEndChris | Deutsch role</title>" in client.get("/de").text
    about = client.get("/de/about").text
    assert "<title>Über mich | BackEndChris</title>" in about
    assert "Über BackEndChris, Deutsch role: Kenntnisse, Berufserfahrung und Ausbildung." in about
    assert (
        "Mär 2020 – heute" in about
        and "Sep 2016 – heute" in about
        and "Mar 2020" not in about
        and "Entwickler, Acme" in about
    )
    assert "<title>Projekte | BackEndChris</title>" in client.get("/de/projects").text
    assert "<title>Kontakt | BackEndChris</title>" in client.get("/de/contact").text
    assert "Mar 2020 – present" in client.get("/about").text
    assert (
        "Deutsche Kategorie" in about
        and "Technische Entscheidungen" in client.get("/de/projects/pokemon").text
    )


def test_search_texts_are_written_per_language(site):
    client, db = site
    change(db, lambda s: s.add_all([
        models.ContentSlot(key="seo_home_title", value="English override"),
        models.ContentSlot(key="seo_home_description", value="English description"),
        models.ContentSlot(key="seo_about_title_de", value="Deutscher Titel"),
    ]))  # fmt: skip
    assert "<title>English override</title>" in client.get("/").text
    german_home = client.get("/de").text
    assert (
        "English override" not in german_home and "<title>BackEndChris | Deutsch role</title>" in german_home
    )
    assert "<title>Deutscher Titel</title>" in client.get("/de/about").text
    assert "Deutscher Titel" not in client.get("/about").text


def test_a_german_title_is_optional_and_overrides_only_when_written(site):
    client, db = site
    assert "<h1>Pokémon API</h1>" in client.get("/de/projects/pokemon").text
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "title_de", "Pokémon-Schnittstelle"))
    assert "<h1>Pokémon-Schnittstelle</h1>" in client.get("/de/projects/pokemon").text
    assert "<h1>Pokémon API</h1>" in client.get("/projects/pokemon").text
    body = client.get("/de/projects/pokemon").text.split("</header>")[1]  # the switcher has lang="en"
    assert 'lang="en"' not in body


def test_a_missing_required_text_shows_english_marked_and_unindexed(site):
    client, db = site
    change(db, lambda s: s.delete(s.get(models.ContentSlot, "headline_de")))
    home = client.get("/de")
    assert "BackEnd" in home.text and 'lang="en"' in home.text
    assert re.search(r'<h1 lang="en"[^>]*>[^<]*headline|<h1 lang="en"', home.text)
    assert '<meta name="robots" content="noindex">' in head(home.text) and alternates(home.text) == {}
    assert alternates(client.get("/").text) == {}  # no promise of a page that is not ready
    xml = client.get("/sitemap.xml").text
    assert f"<loc>{SITE}/</loc>" in xml and f"<loc>{SITE}/de</loc>" not in xml
    assert f"<loc>{SITE}/de/about</loc>" in xml  # the other pages are not affected
    assert alternates(client.get("/de/about").text)["de"] == SITE + "/de/about"
    assert client.get("/de").status_code == 200


def test_a_partly_translated_case_study_marks_its_english_sections(site):
    client, db = site
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "lessons_de", ""))
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "problem_de", ""))
    page = client.get("/de/projects/pokemon").text
    assert re.search(r'section-body">\s*<p[^>]*lang="en"', page)
    assert 'name="robots" content="noindex"' in head(page)
    assert f"<loc>{SITE}/de/projects/pokemon</loc>" not in client.get("/sitemap.xml").text
    assert "Deutsch decisions" in page  # the translated sections are German
    assert alternates(client.get("/de/projects/routewise").text)  # other projects are unaffected


def test_a_new_english_entry_does_not_change_the_published_german_site(site):
    client, db = site
    before = {path: client.get(german(path)).text for path in ("/", "/about", "/projects", "/contact")}
    change(db, lambda s: s.add_all([
        models.Project(slug="fresh", title="Fresh project", summary="New", problem="Fresh case study"),
        models.Experience(title="New job", org="New org", start_date=date(2024, 1, 1), description="Fresh"),
        models.Skill(name="Rust", category="Brand new category"),
    ]))  # fmt: skip
    for path, html in before.items():
        assert client.get(german(path)).text == html, path
    assert (
        "Fresh project" in client.get("/projects").text and "Brand new category" in client.get("/about").text
    )
    assert client.get("/projects/fresh").status_code == 200
    assert client.get("/de/projects/fresh").status_code == 404
    xml = client.get("/sitemap.xml").text
    assert f"<loc>{SITE}/projects/fresh</loc>" in xml and "/de/projects/fresh" not in xml
    page = client.get("/projects/fresh").text
    assert alternates(page) == {} and '<a href="/de/projects" lang="de"' in page
    assert alternates(client.get("/de/projects").text)  # the list is still complete and indexed


def test_empty_optional_english_fields_need_no_german(site):
    client, db = site
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "challenges", ""))
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "challenges_de", ""))
    assert alternates(client.get("/de/projects/pokemon").text)


def test_german_only_text_is_never_shown(site):
    client, db = site
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "challenges", ""))
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "challenges_de", "Nur auf Deutsch"))
    assert "Nur auf Deutsch" not in client.get("/de/projects/pokemon").text  # the English one is empty


def test_a_project_without_german_text_is_left_out_but_one_with_a_title_only_is_partial(site):
    client, db = site
    change(db, lambda s: [setattr(s.get(models.Project, "routewise"), f.key, "") for f in
                          models.Project.__table__.columns if f.key.endswith("_de")])  # fmt: skip
    assert client.get("/de/projects/routewise").status_code == 404
    assert "RouteWise" not in client.get("/de/projects").text and "RouteWise" in client.get("/projects").text
    change(db, lambda s: setattr(s.get(models.Project, "routewise"), "title_de", "Routenplaner"))
    page = client.get("/de/projects/routewise")
    assert page.status_code == 200 and "Routenplaner" in page.text and 'name="robots"' in head(page.text)


def test_error_pages_and_empty_states_follow_the_language(site):
    client, _ = site
    missing = client.get("/de/nothing-here")
    assert missing.status_code == 404 and "Seite nicht gefunden" in missing.text
    assert '<a href="/de">Zur Startseite</a>' in missing.text and 'lang="de"' in missing.text
    assert "Page not found" not in missing.text
    english = client.get("/nothing-here")
    assert "Page not found" in english.text and '<a href="/">Go to the home page</a>' in english.text
    assert client.get("/de/projects/does-not-exist").status_code == 404
    assert 'href="/de" lang="de"' in missing.text and 'href="/" lang="en"' in missing.text
    change(site[1], lambda s: s.execute(models.Project.__table__.delete()))
    assert "Noch keine Projekte vorhanden." in client.get("/de/projects").text
    assert "No projects to show yet." in client.get("/projects").text


def test_trailing_slash_head_and_legal_addresses(site):
    client, _ = site
    response = client.get("/de/", follow_redirects=False)
    assert response.status_code == 308 and response.headers["location"] == "/de"
    assert client.head("/de").status_code == 200 and client.head("/de/about").status_code == 200
    for path, target in (("/de/impressum", "/impressum"), ("/de/datenschutz", "/datenschutz")):
        moved = client.get(path, follow_redirects=False)
        assert moved.status_code == 308 and moved.headers["location"] == target
    assert client.get("/de/privacy").status_code == 404
    assert (
        client.get("/de/media/x.jpg").status_code == 404 and client.get("/de/robots.txt").status_code == 404
    )


@pytest.mark.parametrize("path", ["/de", "/de/about", "/de/projects/pokemon", "/de/nothing"])
def test_german_pages_have_the_same_security_rules(site, path):
    client, _ = site
    response = client.get(path)
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff" and "set-cookie" not in response.headers
    assert "<script" not in response.text
    markup = re.sub(r'<link rel="(?:canonical|alternate)"[^>]*>', "", response.text)
    loaded = re.findall(r'<(?:link|script|img|iframe|source)\b[^>]*?\b(?:href|src)="([^"]*)"', markup)
    assert loaded and all(url.startswith(("/", "data:")) and not url.startswith("//") for url in loaded)


def test_german_text_is_escaped_like_english(site):
    client, db = site
    change(db, lambda s: setattr(s.get(models.ContentSlot, "headline_de"), "value", "<b>x</b> {{ 7*7 }}"))
    page = client.get("/de").text
    assert "&lt;b&gt;x&lt;/b&gt; {{ 7*7 }}" in page and "<b>x</b>" not in page


def test_seeding_again_never_changes_german_content(site):
    client, db = site
    before = client.get("/de/projects/pokemon").text
    run_seed(db, load_seed_file(DEFAULT_SEED_FILE))
    assert client.get("/de/projects/pokemon").text == before


# --- no false "missing translation" warnings ---------------------------------------------------------------


def test_the_same_text_in_both_languages_counts_as_translated(site):
    """Proper names and technical terms are written once in each language; nothing compares them."""
    client, db = site
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "summary_de", "Pokémon API"))
    change(db, lambda s: setattr(s.get(models.Project, "pokemon"), "summary", "Pokémon API"))
    page = client.get("/de/projects/pokemon").text
    assert alternates(page) and 'name="robots"' not in head(page)
    with Session(db) as s:
        assert translation.release_problems(content.get_slots(s), content.get_projects(s)) == []


def test_shared_fields_and_empty_optional_fields_need_no_german(db):
    """Skill names, organisations, schools, links and intentionally empty fields never ask for German."""
    with Session(db) as s, s.begin():
        s.add_all(
            [
                models.Skill(name="PostgreSQL", category="Data", category_de="Daten"),
                models.Skill(name="FastAPI", category="Data"),
                models.Experience(
                    title="Dev", org="Acme GmbH", start_date=date(2020, 1, 1), title_de="Entw."
                ),
                models.Education(
                    title="BSc", school="Uni Wien", start_date=date(2016, 9, 1), title_de="Bachelor"
                ),
                models.Certification(title="AWS Cloud Practitioner", issuer="Amazon"),
                models.Project(
                    slug="p", title="P", summary="S", summary_de="Z", github_url="https://example.com/p"
                ),
            ]
        )
        s.add(models.ContentSlot(key="linkedin_url", value="https://example.com/in"))  # shared
        s.add(models.ContentSlot(key="contact_email", value="a@example.com"))  # shared
    with Session(db) as s:
        entries = [
            *s.scalars(select(models.Skill)),
            *s.scalars(select(models.Experience)),
            *s.scalars(select(models.Education)),
            *s.scalars(select(models.Certification)),
            *content.get_projects(s),
        ]
        slots_now = content.get_slots(s)
    assert translation.release_problems(slots_now, entries) == []
    # an English description left empty needs no German description, even next to a German title
    assert translation.gaps(entries[2]) == [] and translation.status(entries[2]) == "complete"


def test_only_blank_german_is_missing(db):
    with Session(db) as s, s.begin():
        s.add(models.Project(slug="p", title="P", summary="S", summary_de="   "))
    with Session(db) as s:
        assert translation.status(s.get(models.Project, "p")) == "pending"


def test_the_profile_caption_uses_a_spaced_hyphen_in_both_languages(site):
    client, db = site
    change(
        db, lambda s: s.merge(models.ContentSlot(key="photo", value="/static/og-image.png"))
    )  # the figure needs one
    for path in ("/", "/de"):
        caption = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", client.get(path).text, re.S).group(1)
        assert caption.startswith("BackEndChris - ") and "\u2014" not in caption, path
