import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, UniqueConstraint, inspect, text
from sqlalchemy.exc import OperationalError

from app.models import Base
from tests.conftest import alembic_config, migrate

TABLES = {"content_slot", "skill", "experience", "education", "project", "setting", "seed_record"}
TABLES |= {"admin_user", "admin_recovery_code", "admin_session", "login_attempt", "certification"}


def _tables(engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def test_single_head():
    assert len(ScriptDirectory.from_config(alembic_config("unused")).get_heads()) == 1


def test_upgrade_downgrade_upgrade(empty_db, test_database_url):
    assert _tables(empty_db) == set()
    migrate(test_database_url)
    assert _tables(empty_db) == TABLES | {"alembic_version"}
    command.downgrade(alembic_config(test_database_url), "base")
    assert _tables(empty_db) == {"alembic_version"}
    migrate(test_database_url)
    assert _tables(empty_db) == TABLES | {"alembic_version"}


def test_no_drift_between_models_and_migrations(db):
    with db.connect() as conn:
        context = MigrationContext.configure(
            conn, opts={"compare_type": True, "compare_server_default": True}
        )
        assert compare_metadata(context, Base.metadata) == []


def test_constraint_names_match_models(db):
    """compare_metadata ignores check constraints, so compare their names (and uniques) explicitly."""
    inspector = inspect(db)
    for table in Base.metadata.sorted_tables:
        expected_checks = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        expected_uniques = {c.name for c in table.constraints if isinstance(c, UniqueConstraint)}
        assert {c["name"] for c in inspector.get_check_constraints(table.name)} == expected_checks, table.name
        assert {c["name"] for c in inspector.get_unique_constraints(table.name)} == expected_uniques
        assert inspector.get_pk_constraint(table.name)["name"] == f"pk_{table.name}"


def test_upgrading_from_0001_keeps_existing_content(empty_db, test_database_url):
    migrate(test_database_url, "0001")
    with empty_db.begin() as conn:
        conn.execute(text("INSERT INTO content_slot (key, value) VALUES ('headline', 'Kept')"))
        conn.execute(text("INSERT INTO project (slug, title, summary) VALUES ('demo', 'Demo', 'Kept too')"))
    migrate(test_database_url)
    with empty_db.connect() as conn:
        assert conn.execute(text("SELECT value FROM content_slot")).scalar_one() == "Kept"
        assert conn.execute(text("SELECT summary FROM project")).scalar_one() == "Kept too"


def _columns(engine) -> dict:
    query = text(
        "SELECT table_name, column_name, data_type, character_maximum_length, is_nullable, column_default "
        "FROM information_schema.columns WHERE table_schema = current_schema()"
    )
    with engine.connect() as conn:
        return {(row[0], row[1]): tuple(row[2:]) for row in conn.execute(query)}


REVISIONS = [s.revision for s in ScriptDirectory.from_config(alembic_config("unused")).walk_revisions()]


@pytest.mark.parametrize("revision", REVISIONS[1:])  # every revision before the newest
def test_head_schema_still_serves_the_code_of_every_earlier_revision(empty_db, test_database_url, revision):
    """Rollback runs an old image on the new schema and never downgrades, so migrations may only add or
    widen. This compares columns; constraints and data changes still need review."""
    migrate(test_database_url, revision)
    before = _columns(empty_db)
    migrate(test_database_url)
    after = _columns(empty_db)
    for column, (kind, length, nullable, _) in before.items():
        assert column in after, f"{column} was removed or renamed"
        new_kind, new_length, new_nullable, _ = after[column]
        assert new_kind == kind, f"{column} changed type"
        assert new_length is None or (length is not None and new_length >= length), f"{column} narrowed"
        assert new_nullable == "YES" or nullable == "NO", f"{column} became required"
    old_tables = {table for table, _ in before}
    for column, (_, _, nullable, default) in after.items():
        if column not in before and column[0] in old_tables:
            assert nullable == "YES" or default is not None, f"{column}: old code cannot insert rows"


def test_migration_gives_up_instead_of_waiting_for_a_lock(empty_db, test_database_url):
    migrate(test_database_url, "0001")
    config = alembic_config(test_database_url)
    config.attributes["lock_timeout"] = "500ms"
    with empty_db.connect() as holder:
        holder.execute(text("LOCK TABLE content_slot IN ACCESS SHARE MODE"))
        with pytest.raises(OperationalError, match="lock timeout"):
            command.upgrade(config, "head")
        holder.rollback()
    with empty_db.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0001"


def test_upgrading_from_0005_adds_an_empty_optional_video_link_and_keeps_everything(
    empty_db, test_database_url
):
    migrate(test_database_url, "0005")
    with empty_db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO content_slot (key, value) "
                "VALUES ('headline', 'Kept'), ('headline_de', 'Behalten')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO project (slug, title, summary, github_url, docs_url, summary_de) "
                "VALUES ('demo', 'Demo', 'Kept', 'https://github.com/x/y', "
                "'https://docs.example/d', 'Behalten')"
            )
        )
    migrate(test_database_url)
    with empty_db.connect() as conn:
        row = conn.execute(
            text("SELECT title, summary, github_url, docs_url, summary_de, video_url FROM project")
        ).one()
        assert tuple(row) == (
            "Demo",
            "Kept",
            "https://github.com/x/y",
            "https://docs.example/d",
            "Behalten",
            None,
        )
        assert conn.execute(text("SELECT count(*) FROM content_slot")).scalar_one() == 2
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0006"
    # the 0005 image's insert (no video column named) still works; a bad address is refused by the database
    with empty_db.begin() as conn:
        conn.execute(
            text("INSERT INTO project (slug, title, summary) VALUES ('old', 'Old', 'Inserted by 0005 code')")
        )
        conn.execute(text("UPDATE project SET video_url = 'https://youtu.be/abc123' WHERE slug = 'old'"))
    for bad in (
        "https://youtu.be",
        "https://evil.example/x",
        "https://youtube.com.evil.example/x",
        "http://youtu.be/x",
    ):
        with pytest.raises(Exception, match="video_url_youtube"), empty_db.begin() as conn:
            conn.execute(text("UPDATE project SET video_url = :v WHERE slug = 'old'"), {"v": bad})
    command.downgrade(alembic_config(test_database_url), "0005")
    with empty_db.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM project")).scalar_one() == 2


def test_upgrading_from_0004_keeps_all_content_and_starts_german_empty(empty_db, test_database_url):
    """The live site is on 0004 with real content: 0005 adds German columns and changes nothing else."""
    migrate(test_database_url, "0004")
    with empty_db.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO content_slot (key, value) VALUES ('headline', 'Kept'), ('photo', 'media/a.jpg')"
            )
        )
        conn.execute(
            text("INSERT INTO project (slug, title, summary, problem) VALUES ('demo', 'Demo', 'Kept', 'P')")
        )
        conn.execute(text("INSERT INTO skill (name, category) VALUES ('SQL', 'Data')"))
        conn.execute(
            text("INSERT INTO experience (title, org, start_date) VALUES ('Dev', 'Acme', '2020-03-01')")
        )
    migrate(test_database_url)
    with empty_db.connect() as conn:
        project = conn.execute(
            text("SELECT title, summary, problem, title_de, summary_de, problem_de, lessons_de FROM project")
        ).one()
        assert tuple(project) == ("Demo", "Kept", "P", "", "", "", "")
        assert conn.execute(text("SELECT category, category_de FROM skill")).one() == ("Data", "")
        assert conn.execute(text("SELECT title, title_de, description_de FROM experience")).one() == (
            "Dev",
            "",
            "",
        )
        assert conn.execute(text("SELECT count(*) FROM content_slot")).scalar_one() == 2
    # the previous image's inserts (no German columns named) still work on the new schema
    with empty_db.begin() as conn:
        conn.execute(
            text("INSERT INTO project (slug, title, summary) VALUES ('old', 'Old', 'Inserted by 0004 code')")
        )
    command.downgrade(alembic_config(test_database_url), "0004")
    with empty_db.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM project")).scalar_one() == 2
