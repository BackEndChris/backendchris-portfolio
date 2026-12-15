"""Editing content through the admin panel, and seeing it on the public site (docs/launch-plan.md, L2)."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.release import find_placeholders
from app.routers import admin_content
from app.services import slots
from tests.test_admin import client, count, csrf_token, login, post, recovery_codes  # noqa: F401


@pytest.fixture
def editor(client):  # noqa: F811
    assert login(client).status_code == 303
    token = csrf_token(client)

    def save(path, **data):
        return post(client, path, {"csrf_token": token} | data)

    client.save = save
    return client


def test_profile_text_is_saved_shown_and_removable(editor, db):
    response = editor.save(
        "/admin/text", name="Test Person", headline="I build APIs", intro="One.\r\n\r\nTwo."
    )
    assert response.status_code == 303 and response.headers["location"] == "/admin/text?saved=1"
    home = editor.get("/").text
    assert "I build APIs" in home and "Test Person" in home and ">One.</p>" in home and ">Two.</p>" in home
    assert 'value="I build APIs"' in editor.get("/admin/text").text

    editor.save("/admin/text", headline="")
    assert "I build APIs" not in editor.get("/").text
    with Session(db) as s:
        assert s.get(models.ContentSlot, "headline") is None and s.get(models.ContentSlot, "name")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("contact_email", "not-an-address"),
        ("linkedin_url", "javascript:alert(1)"),
        ("github_url", "http://example.com"),
        ("name", "two\nlines"),
        ("name", "x" * 201),
        ("headline", "nul\x00byte"),
    ],
)
def test_bad_values_are_refused_and_nothing_is_saved(editor, db, field, value):
    response = editor.save("/admin/text", **{"role": "Developer", field: value})
    assert response.status_code == 422 and "Nothing was saved" in response.text
    assert count(db, models.ContentSlot) == 0


def test_stored_text_cannot_inject_markup(editor):
    editor.save("/admin/text", name='"><script>alert(1)</script>', bio="</textarea><script>x</script>")
    for path in ("/", "/about", "/admin/text"):
        assert "<script>" not in editor.get(path).text


ENTRIES = {
    "skills": ({"name": "SQL", "category": "Data"}, "/about", "SQL"),
    "experience": (
        {"title": "Developer", "org": "Acme", "start_date": "2020-01-01", "description": "Built things."},
        "/about",
        "Developer, Acme",
    ),
    "education": ({"title": "BSc", "school": "Uni", "start_date": "2015-09-01"}, "/about", "BSc, Uni"),
    "certifications": (
        {"title": "Cert", "issuer": "Body", "url": "https://example.com/c"},
        "/about",
        "Cert, Body",
    ),
    "projects": (
        {
            "slug": "demo",
            "title": "Demo",
            "summary": "A demo",
            "stack": "Python, SQL",
            "github_url": "https://github.com/BackEndChris/demo",
            "problem": "A problem.",
        },
        "/projects",
        "https://github.com/BackEndChris/demo",
    ),
}


def test_every_kind_is_covered():
    assert set(ENTRIES) == set(admin_content.KINDS)


@pytest.mark.parametrize("name", sorted(ENTRIES))
def test_an_entry_can_be_added_changed_and_deleted(editor, db, name):
    data, page, shown = ENTRIES[name]
    model = admin_content.KINDS[name].model
    assert editor.get(f"/admin/{name}/new").status_code == 200

    response = editor.save(f"/admin/{name}/new", **data)
    assert response.status_code == 303, response.text
    edit_path = response.headers["location"].split("?")[0]
    assert shown in editor.get(page).text and count(db, model) == 1
    assert editor.get(edit_path).status_code == 200
    assert edit_path in editor.get(f"/admin/{name}").text

    first = admin_content.KINDS[name].fields[0].name
    changed = {k: v for k, v in data.items() if k != "slug"} | {first: "Renamed"}
    assert editor.save(edit_path, **changed).status_code == 303
    assert "Renamed" in editor.get(page).text

    assert editor.get(f"{edit_path}/delete").status_code == 200 and count(db, model) == 1
    assert editor.save(f"{edit_path}/delete").headers["location"] == f"/admin/{name}"
    assert count(db, model) == 0 and "Renamed" not in editor.get(page).text


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("skills", {"name": "SQL"}, "required"),
        ("experience", {"title": "a", "org": "b", "start_date": "yesterday"}, "YYYY-MM-DD"),
        (
            "education",
            {"title": "a", "school": "b", "start_date": "2020-01-02", "end_date": "2020-01-01"},
            "before the start",
        ),
        ("projects", {"slug": "Not A Slug", "title": "a", "summary": "b"}, "lower-case"),
        ("projects", {"slug": "new", "title": "a", "summary": "b"}, "lower-case"),
        ("skills", {"name": "a", "category": "b", "sort_order": "-1"}, "whole number"),
    ],
)
def test_invalid_entries_are_explained(editor, db, name, data, message):
    response = editor.save(f"/admin/{name}/new", **data)
    assert response.status_code == 422 and message in response.text
    assert count(db, admin_content.KINDS[name].model) == 0


def test_duplicates_are_refused(editor, db):
    for name in ("skills", "projects"):
        assert editor.save(f"/admin/{name}/new", **ENTRIES[name][0]).status_code == 303
        assert editor.save(f"/admin/{name}/new", **ENTRIES[name][0]).status_code == 422


def test_editing_keeps_the_fields_the_panel_does_not_offer(editor, db):
    with Session(db) as s, s.begin():
        s.add(models.Project(slug="demo", title="Demo", summary="s", demo_path="/projects/demo/demo"))
    assert "demo_path" not in editor.get("/admin/projects/demo").text
    editor.save("/admin/projects/demo", title="Demo 2", summary="s", slug="other")
    with Session(db) as s:
        project = s.scalars(select(models.Project)).one()
    assert (project.slug, project.title, project.demo_path) == ("demo", "Demo 2", "/projects/demo/demo")


def test_search_texts_override_the_defaults_and_go_with_their_project(editor, db):
    editor.save("/admin/projects/new", **ENTRIES["projects"][0])
    editor.save("/admin/seo", seo_home_title="My title", seo_project_demo_description="About the demo")
    assert "<title>My title</title>" in editor.get("/").text
    assert 'content="About the demo"' in editor.get("/projects/demo").text
    editor.save("/admin/projects/demo/delete")
    with Session(db) as s:
        assert s.get(models.ContentSlot, "seo_project_demo_description") is None


def test_skill_categories_follow_their_lowest_number(editor):
    for name, category, order in [("a", "Alpha", "5"), ("z", "Zulu", "1"), ("b", "Alpha", "9")]:
        editor.save("/admin/skills/new", name=name, category=category, sort_order=order)
    about = editor.get("/about").text
    assert about.index(">Zulu<") < about.index(">Alpha<")


@pytest.mark.parametrize(
    "path", ["/admin/nothing", "/admin/skills/999", "/admin/skills/abc", "/admin/projects/none"]
)
def test_unknown_entries_are_not_found(editor, path):
    assert editor.get(path).status_code == 404


def test_content_changes_need_the_csrf_token(editor, db):
    response = post(editor, "/admin/skills/new", {"name": "SQL", "category": "Data", "csrf_token": "no"})
    assert response.status_code == 403 and count(db, models.Skill) == 0


def test_left_over_slots_do_not_block_a_release(db):
    """Databases seeded before decision 0006 still hold privacy facts that nothing shows."""
    with Session(db) as s, s.begin():
        s.add(models.ContentSlot(key="privacy_hosting", value="[PLACEHOLDER] hosting"))
        s.add(models.ContentSlot(key="bio", value="[PLACEHOLDER] bio"))
    assert find_placeholders(db) == ["content_slot.value (bio)"]
    assert set(slots.REQUIRED) <= {f.name for f in slots.PROFILE}


# --- German content (L5): the two languages are edited independently --------------------------------------


def test_english_and_german_text_are_saved_independently(editor, db):
    editor.save("/admin/text", headline="English headline", headline_de="Deutsche Überschrift")
    assert "English headline" in editor.get("/").text and "Deutsche Überschrift" in editor.get("/de").text
    form = editor.get("/admin/text").text
    assert 'name="headline_de"' in form and 'lang="de"' in form and "Headline (German)" in form
    # a post without the German field (the English one only) leaves German alone, and the reverse
    editor.save("/admin/text", headline="Changed English")
    editor.save("/admin/text", headline_de="Geändert")
    with Session(db) as s:
        assert s.get(models.ContentSlot, "headline").value == "Changed English"
        assert s.get(models.ContentSlot, "headline_de").value == "Geändert"
    # an explicitly emptied German text is removed, English stays
    editor.save("/admin/text", headline_de="")
    with Session(db) as s:
        assert s.get(models.ContentSlot, "headline_de") is None
        assert s.get(models.ContentSlot, "headline").value == "Changed English"


def test_editing_a_project_in_one_language_never_touches_the_other(editor, db):
    editor.save(
        "/admin/projects/new",
        slug="demo",
        title="Demo",
        summary="English",
        problem="P",
        problem_de="Deutsch P",
    )
    editor.save(
        "/admin/projects/demo", title="Demo", summary="English 2", problem="P"
    )  # no German fields sent
    with Session(db) as s:
        project = s.get(models.Project, "demo")
        assert project.summary == "English 2" and project.problem_de == "Deutsch P"
    editor.save(
        "/admin/projects/demo", title="Demo", summary="English 2", summary_de="Zusammenfassung"
    )  # only a German field
    with Session(db) as s:
        project = s.get(models.Project, "demo")
        assert (
            project.summary_de == "Zusammenfassung"
            and project.summary == "English 2"
            and project.title == "Demo"
        )


def test_the_list_shows_which_entries_still_need_german(editor):
    editor.save("/admin/projects/new", slug="demo", title="Demo", summary="English")
    assert "German: pending" in editor.get("/admin/projects").text
    editor.save("/admin/projects/demo", title="Demo", summary="English", summary_de="Deutsch")
    assert "German: complete" in editor.get("/admin/projects").text


def test_a_category_has_one_german_name(editor):
    editor.save("/admin/skills/new", name="SQL", category="Data", category_de="Daten")
    editor.save(
        "/admin/skills/new", name="Redis", category="Data"
    )  # allowed: name written elsewhere in the category
    response = editor.save("/admin/skills/new", name="Kafka", category="Data", category_de="Andere")
    assert response.status_code == 422 and "already use" in response.text


def test_deleting_a_project_removes_its_german_search_texts(editor, db):
    editor.save("/admin/projects/new", slug="demo", title="Demo", summary="English")
    with Session(db) as s, s.begin():
        s.add_all(
            models.ContentSlot(key=f"seo_project_demo_{part}", value="x")
            for part in ("title", "title_de", "description_de")
        )
    editor.save("/admin/projects/demo/delete")
    with Session(db) as s:
        assert not [k for k in s.scalars(select(models.ContentSlot.key)) if k.startswith("seo_project_demo")]


def test_a_german_text_is_checked_like_an_english_one(editor, db):
    response = editor.save("/admin/text", headline_de="x" * 201)
    assert response.status_code == 422 and count(db, models.ContentSlot) == 0
    response = editor.save("/admin/text", headline_de="two\nlines")
    assert response.status_code == 422
