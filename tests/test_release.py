"""The release check: what a visitor would see in production, plus mandatory content."""

from datetime import date

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import models, release
from app.config import Settings, get_settings
from app.release import REQUIRED_SLOTS, check_release
from app.seed import DEFAULT_SEED_FILE, load_seed_file, run_seed
from app.services import auth

# Obviously artificial test data; nothing here describes a real person.
READY = {key: f"Test value for {key}" for key in REQUIRED_SLOTS} | {
    "name": "Test Person",
    "contact_email": "contact@example.com",
}
GERMAN = {f"{key}_de": f"Testwert für {key}" for key in ("role", "headline", "intro", "bio")}

KEY = "test-key-" * 4


@pytest.fixture
def settings(test_database_url):
    return Settings(database_url=test_database_url, admin_secret_key=KEY)


def set_up_account(db) -> None:
    with Session(db) as s:
        auth.create_account(s, email="owner@example.com", password="x" * 12, totp_salt="0" * 32, used_step=0)


@pytest.fixture
def ready_db(db):
    """Release-ready content with every optional part left out: no photo, skills, experience or education."""
    with Session(db) as s, s.begin():
        s.add_all(models.ContentSlot(key=key, value=value) for key, value in (READY | GERMAN).items())
        s.add(
            models.Project(
                slug="demo",
                title="Demo",
                summary="A summary",
                problem="A problem",
                summary_de="Eine Zusammenfassung",
                problem_de="Ein Problem",
            )
        )
    set_up_account(db)
    return db


def test_release_ready_content_passes_without_optional_parts(ready_db, settings):
    assert check_release(settings) == []


@pytest.mark.parametrize("key", REQUIRED_SLOTS)
def test_every_mandatory_slot_is_required(ready_db, settings, key):
    with Session(ready_db) as s, s.begin():
        s.delete(s.get(models.ContentSlot, key))
    assert f"missing content slot: {key}" in check_release(settings)


def test_the_owner_must_be_able_to_manage_the_site(ready_db, settings):
    with Session(ready_db) as s, s.begin():
        auth.delete_account(s)
    assert check_release(settings) == ["no admin account: run python -m app.admin setup"]
    without_key = settings.model_copy(update={"admin_secret_key": None})
    assert "the admin panel is off: ADMIN_SECRET_KEY is not set" in check_release(without_key)


def test_at_least_one_project_is_required(ready_db, settings):
    with Session(ready_db) as s, s.begin():
        s.execute(delete(models.Project))
    assert "no projects" in check_release(settings)


def test_contact_addresses_must_be_email_addresses(ready_db, settings):
    with Session(ready_db) as s, s.begin():
        s.get(models.ContentSlot, "contact_email").value = "ask me"
    assert "content slot contact_email is not an email address" in check_release(settings)


def test_placeholder_values_are_found_on_the_rendered_page_and_in_the_database(ready_db, settings):
    with Session(ready_db) as s, s.begin():
        s.scalars(select(models.Project)).one().summary = "[PLACEHOLDER] summary"
    problems = check_release(settings)
    assert "page / shows [PLACEHOLDER]" in problems
    assert "page /projects/demo shows [PLACEHOLDER]" in problems
    assert "placeholder value: project.summary (demo)" in problems


def test_placeholder_written_by_a_template_is_found(ready_db, settings, monkeypatch):
    """No database value contains the marker here, so only rendering can find it."""
    original = release._get

    async def with_template_placeholder(app, path):
        status, body = await original(app, path)
        return status, body + ("[PLACEHOLDER]" if path == "/about" else "")

    monkeypatch.setattr(release, "_get", with_template_placeholder)
    assert check_release(settings) == ["page /about shows [PLACEHOLDER]"]


def test_pages_are_rendered_as_production_would(ready_db, settings):
    """The development settings would print empty-section placeholders; the check must not see those."""
    assert settings.app_env == "development"
    assert not any("[PLACEHOLDER]" in problem for problem in check_release(settings))


def test_committed_seed_content_is_not_releasable(db, settings):
    run_seed(db, load_seed_file(DEFAULT_SEED_FILE))
    problems = check_release(settings)
    assert "page / shows [PLACEHOLDER]" in problems and "page /about shows [PLACEHOLDER]" in problems


def test_cli_exit_code(db, test_database_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setenv("ADMIN_SECRET_KEY", KEY)
    get_settings.cache_clear()
    try:
        assert release.main() == 1
        assert "Not ready for release" in capsys.readouterr().out
        with Session(db) as s, s.begin():
            s.add_all(models.ContentSlot(key=key, value=value) for key, value in (READY | GERMAN).items())
            s.add(
                models.Project(
                    slug="demo", title="Demo", summary="A summary", summary_de="Eine Zusammenfassung"
                )
            )
        set_up_account(db)
        assert release.main() == 0
    finally:
        get_settings.cache_clear()


def test_cli_reports_an_unreadable_database_without_details(empty_db, test_database_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    get_settings.cache_clear()
    try:
        assert release.main() == 1
        assert "cannot be read" in capsys.readouterr().err
    finally:
        get_settings.cache_clear()


# --- German (L5): both languages must be complete for a release -------------------------------------------


def test_missing_german_text_blocks_the_release_and_names_each_gap(ready_db, settings):
    with Session(ready_db) as s, s.begin():
        s.delete(s.get(models.ContentSlot, "headline_de"))
        s.add(models.Project(slug="fresh", title="Fresh", summary="New"))
        s.add(models.Experience(title="Job", org="Org", start_date=date(2024, 1, 1)))
        s.get(models.Project, "demo").problem_de = ""
    problems = check_release(settings)
    assert "missing German text: content slot headline" in problems
    assert "no German text yet: project:fresh" in problems
    assert any(p.startswith("no German text yet: experience") for p in problems)
    assert "missing German text: project:demo problem" in problems


def test_empty_optional_english_fields_and_overrides_need_no_german(ready_db, settings):
    with Session(ready_db) as s, s.begin():
        s.get(models.Project, "demo").lessons = ""  # intentionally empty, so no German is wanted
        s.add(models.Certification(title="Cert", issuer="Org", issued_date=date(2023, 1, 1)))
    assert not any("Cert" in p or "lessons" in p or "title" in p for p in check_release(settings))


def test_the_german_pages_are_rendered_by_the_check(ready_db, settings, monkeypatch):
    seen = []
    original = release._get

    async def record(app, path):
        seen.append(path)
        return await original(app, path)

    monkeypatch.setattr(release, "_get", record)
    check_release(settings)
    assert {"/", "/de", "/about", "/de/about", "/projects/demo", "/de/projects/demo", "/de/contact"} <= set(
        seen
    )
