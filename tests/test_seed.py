from datetime import date

import pytest
import yaml
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.config import get_settings
from app.release import find_placeholders
from app.seed import DEFAULT_SEED_FILE, SeedFile, load_seed_file, main, run_seed


def seed_data(**overrides) -> SeedFile:
    data = {
        "content_slots": {"headline": "Seed headline"},
        "skills": [{"key": "sql", "name": "SQL", "category": "Data"}],
        "experience": [{"key": "job", "title": "Dev", "org": "Org", "start_date": "2020-01-01"}],
        "education": [{"key": "course", "title": "Course", "school": "School", "start_date": "2019-01-01"}],
        "projects": [{"slug": "demo", "title": "Demo", "summary": "Seed summary"}],
    }
    return SeedFile.model_validate(data | overrides)


def snapshot(engine) -> dict:
    """Every row of every table, including timestamps, so any write at all is detected."""
    with engine.connect() as conn:
        return {
            t.name: sorted(map(tuple, conn.execute(select(t))), key=repr)
            for t in models.Base.metadata.sorted_tables
        }


def one(session, model):
    return session.scalars(select(model)).one()


def test_apply_inserts_everything_once(db):
    result = run_seed(db, seed_data())
    assert len(result.inserted) == 5 and not result.kept and not result.replaced


def test_second_apply_changes_nothing(db):
    run_seed(db, seed_data())
    before = snapshot(db)
    result = run_seed(db, seed_data())
    assert not result.inserted and not result.replaced and len(result.kept) == 5
    assert snapshot(db) == before


def test_apply_preserves_edits(db):
    run_seed(db, seed_data())
    with Session(db) as s, s.begin():
        one(s, models.ContentSlot).value = "Edited headline"
        one(s, models.Skill).name = "PostgreSQL"  # renamed: must not be re-added under the old name
        one(s, models.Experience).title = "Senior Dev"
        one(s, models.Project).summary = "Edited summary"
    before = snapshot(db)
    run_seed(db, seed_data(content_slots={"headline": "A newer seed headline"}))
    assert snapshot(db) == before


def test_apply_does_not_resurrect_deleted_content(db):
    run_seed(db, seed_data())
    with Session(db) as s, s.begin():
        s.delete(one(s, models.Skill))
        s.delete(one(s, models.Project))
    run_seed(db, seed_data())
    with Session(db) as s:
        assert s.scalars(select(models.Skill)).all() == []
        assert s.scalars(select(models.Project)).all() == []


def test_apply_keeps_rows_that_already_existed_before_seeding(db):
    with Session(db) as s, s.begin():
        s.add(models.ContentSlot(key="headline", value="Written by hand"))
        s.add(models.Skill(name="SQL", category="Data", sort_order=7))
    run_seed(db, seed_data())
    with Session(db) as s:
        assert one(s, models.ContentSlot).value == "Written by hand"
        assert (one(s, models.Skill).sort_order, one(s, models.Skill).seed_key) == (7, None)


def test_apply_adds_only_new_items(db):
    run_seed(db, seed_data())
    result = run_seed(db, seed_data(content_slots={"headline": "x", "intro": "New"}))
    assert result.inserted == ["content_slot:intro"]


def test_replace_overwrites_seeded_items_only(db):
    run_seed(db, seed_data())
    with Session(db) as s, s.begin():
        one(s, models.ContentSlot).value = "Edited"
        s.delete(one(s, models.Project))
        s.add(models.Skill(name="Admin skill", category="Data"))
    result = run_seed(db, seed_data(), replace=True)
    assert "content_slot:headline" in result.replaced and result.inserted == ["project:demo"]
    with Session(db) as s:
        assert one(s, models.ContentSlot).value == "Seed headline"
        assert sorted(s.scalars(select(models.Skill.name))) == ["Admin skill", "SQL"]


def test_failed_run_is_rolled_back_completely(db):
    bad = seed_data(
        experience=[
            {
                "key": "job",
                "title": "Dev",
                "org": "Org",
                "start_date": date(2020, 1, 1),
                "end_date": date(2019, 1, 1),
            }
        ]
    )
    with pytest.raises(IntegrityError):
        run_seed(db, bad)
    assert all(rows == [] for rows in snapshot(db).values())


@pytest.mark.parametrize(
    "override",
    [
        {"unknown_section": []},
        {"projects": [{"slug": "demo", "title": "T", "summary": "S", "sumary": "typo"}]},
        {"projects": [{"slug": "demo", "title": "T", "summary": "S"}] * 2},
        {"skills": [{"key": "Bad Key", "name": "n", "category": "c"}]},
        {"content_slots": {"Bad Key": "v"}},
    ],
)
def test_invalid_seed_files_are_rejected(override):
    with pytest.raises(ValidationError):
        seed_data(**override)


def test_committed_seed_file_applies_and_is_flagged_as_placeholder(db):
    seed = load_seed_file(DEFAULT_SEED_FILE)
    run_seed(db, seed)
    assert run_seed(db, seed).inserted == []
    found = find_placeholders(db)
    assert "content_slot.value (headline)" in found and "project.challenges (pokemon)" in found
    assert "project.problem (pokemon)" not in found
    with Session(db) as s:
        assert s.get(models.ContentSlot, "name").value == "BackEndChris"


def test_no_placeholders_reported_for_real_content(db):
    run_seed(db, seed_data())
    assert find_placeholders(db) == []


@pytest.fixture
def cli_database(db, test_database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    get_settings.cache_clear()
    yield db
    get_settings.cache_clear()


def test_cli_replace_requires_confirmation(cli_database, capsys):
    assert main(["apply"]) == 0
    with Session(cli_database) as s, s.begin():
        s.get(models.ContentSlot, "headline").value = "Edited"
    before = snapshot(cli_database)
    assert main(["replace"]) == 2
    assert snapshot(cli_database) == before
    assert "--yes" in capsys.readouterr().err
    assert main(["replace", "--yes"]) == 0
    assert snapshot(cli_database) != before


def test_replace_writes_only_the_fields_the_file_states(db):
    run_seed(db, seed_data())
    with Session(db) as s, s.begin():
        project = one(s, models.Project)
        project.docs_url, project.image, project.stack = "https://docs.example", "/static/a.png", "Python"
        one(s, models.Experience).description = "Written in the admin panel"
        one(s, models.Experience).end_date = date(2021, 1, 1)
        one(s, models.Skill).sort_order = 7
        project.summary = "Edited summary"
    run_seed(db, seed_data(), replace=True)
    with Session(db) as s:
        project = one(s, models.Project)
        assert project.summary == "Seed summary"  # stated in the file
        assert (project.docs_url, project.image, project.stack) == (
            "https://docs.example",
            "/static/a.png",
            "Python",
        )
        job = one(s, models.Experience)
        assert (job.description, job.end_date) == ("Written in the admin panel", date(2021, 1, 1))
        assert one(s, models.Skill).sort_order == 7


def test_replace_applies_an_explicitly_empty_value(db):
    run_seed(db, seed_data())
    with Session(db) as s, s.begin():
        one(s, models.Project).external_url = "https://old.example"
    seed = seed_data(projects=[{"slug": "demo", "title": "Demo", "summary": "S", "external_url": None}])
    run_seed(db, seed, replace=True)
    with Session(db) as s:
        assert one(s, models.Project).external_url is None


def test_replace_only_changes_the_selected_item(db):
    run_seed(db, seed_data())
    with Session(db) as s, s.begin():
        one(s, models.ContentSlot).value = "Edited headline"
        one(s, models.Project).summary = "Edited summary"
    result = run_seed(db, seed_data(), replace=True, only={"project:demo"})
    assert result.replaced == ["project:demo"] and not result.inserted
    with Session(db) as s:
        assert one(s, models.ContentSlot).value == "Edited headline"
        assert one(s, models.Project).summary == "Seed summary"


def test_unknown_only_item_changes_nothing(cli_database, capsys):
    before = snapshot(cli_database)
    assert main(["replace", "--yes", "--only", "project:nope"]) == 2
    assert snapshot(cli_database) == before
    assert "project:nope" in capsys.readouterr().err


@pytest.mark.parametrize(
    "yaml_text",
    [
        "content_slots:\n  headline: first\n  headline: second\n",
        "projects: []\nprojects: []\n",
        "projects:\n  - {slug: a, title: T, summary: S, title: U}\n",
    ],
)
def test_duplicate_yaml_keys_are_rejected(tmp_path, yaml_text):
    path = tmp_path / "seed.yaml"
    path.write_text(yaml_text, encoding="utf-8")
    with pytest.raises(yaml.YAMLError, match="duplicate key"):
        load_seed_file(path)
