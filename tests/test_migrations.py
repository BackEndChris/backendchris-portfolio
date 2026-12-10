from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import CheckConstraint, UniqueConstraint, inspect, text

from app.models import Base
from tests.conftest import alembic_config, migrate

TABLES = {"content_slot", "skill", "experience", "education", "project", "setting", "seed_record"}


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
