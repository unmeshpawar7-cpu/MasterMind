# Module 7 | Day 4 | Alembic migrations
"""Alembic environment: which database, and what the schema should look like."""
from logging.config import fileConfig

from alembic import context

from app.database import database_url, get_engine
from app.schema import metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Autogenerate compares the database with this.
target_metadata = metadata


def run_migrations_offline() -> None:
    """Write the SQL to the screen instead of running it (alembic upgrade head --sql)."""
    context.configure(url=database_url(), target_metadata=target_metadata,
                      literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Connect to the database and run the migrations."""
    with get_engine(config.attributes.get("database_url")).connect() as connection:
        # render_as_batch lets SQLite change existing tables; PostgreSQL runs plain ALTER TABLE.
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
