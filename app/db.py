"""Database engine and readiness probe."""

from sqlalchemy import Engine, create_engine, text


def create_db_engine(database_url: str, connect_timeout_seconds: int) -> Engine:
    # pool_pre_ping drops dead connections; the short connect timeout keeps /ready fast when the DB is down.
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": connect_timeout_seconds},
    )


def database_is_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # any failure means "not ready"; details stay out of the response
        return False
    return True
