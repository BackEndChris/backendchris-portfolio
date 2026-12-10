from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import get_settings
from app.models import Base

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logging", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Tests pass their (guarded) test database URL explicitly; normal use reads DATABASE_URL.
url = config.attributes.get("database_url") or get_settings().database_url.get_secret_value()

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    # A migration waiting for a lock would stall every query queued behind it: give up instead. The deploy
    # then fails with the schema unchanged and the old release still serving.
    lock_timeout = config.attributes.get("lock_timeout", "10s")
    engine = create_engine(
        url, poolclass=pool.NullPool, connect_args={"options": f"-c lock_timeout={lock_timeout}"}
    )
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
