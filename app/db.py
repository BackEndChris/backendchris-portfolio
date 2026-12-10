"""Database engine and readiness probe."""

import logging

from sqlalchemy import Engine, create_engine, text

from app.models import Base

logger = logging.getLogger(__name__)

_COLUMNS = text(
    "SELECT table_name, column_name, character_maximum_length FROM information_schema.columns "
    "WHERE table_schema = current_schema()"
)


def create_db_engine(database_url: str, connect_timeout_seconds: int) -> Engine:
    # pool_pre_ping drops dead connections; the short connect timeout keeps /ready fast when the DB is down.
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": connect_timeout_seconds},
    )


def database_is_ready(engine: Engine) -> bool:
    """The database answers and has every column this version of the app uses, at least as wide.

    Extra tables, extra columns and wider columns are fine: after a rollback the previous image runs against
    a newer schema, so readiness must not compare migration revisions. Constraints are not compared.
    """
    try:
        with engine.connect() as conn:
            lengths = {(table, column): length for table, column, length in conn.execute(_COLUMNS)}
    except Exception:  # any failure means "not ready"; details stay out of the response
        return False
    problems = []
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            name, needed = (table.name, column.name), getattr(column.type, "length", None)
            if name not in lengths:
                problems.append(f"{table.name}.{column.name} is missing")
            elif needed and lengths[name] is not None and lengths[name] < needed:
                problems.append(f"{table.name}.{column.name} is shorter than {needed}")
    if problems:
        logger.warning("Database schema is not compatible: %s", "; ".join(problems))
    return not problems
