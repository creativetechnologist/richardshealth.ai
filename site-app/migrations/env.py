"""Runs the migrations against the database in DATABASE_URL (or the local one)."""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool, text

from app.config import database_url
from app.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def run_migrations_online():
    url = config.attributes.get("database_url") or database_url()
    connectable = create_engine(url, poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            # the audit trail (0008) records changes made here as made by a migration
            connection.execute(text("select set_config('audit.source', 'migration', true)"))
            context.run_migrations()
            # and covers any table a migration made, if the event trigger couldn't (see 0008)
            if connection.execute(text("select to_regprocedure('audit_attach_all()')")).scalar():
                connection.execute(text("select audit_attach_all()"))


run_migrations_online()
