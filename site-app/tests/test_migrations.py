from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.config import database_url, sqlalchemy_url
from app.models import Base
from tests.conftest import alembic_config, reset_schema


def test_migrations_match_the_table_definitions(engine):
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == [], "app/models.py and the migrations disagree: make a new migration (see app/models.py)"


def test_four_boards_in_order(conn):
    rows = conn.execute(text("select slug, name from boards order by position")).all()
    assert rows == [("site", "Site feedback"), ("technical", "Technical"), ("my-health", "My health"),
                    ("health-advice", "Health advice")]


def test_downgrade_then_upgrade_again(engine):
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    assert [t for t in inspect(engine).get_table_names() if t != "alembic_version"] == []
    command.upgrade(cfg, "head")
    assert "posts" in inspect(engine).get_table_names()


def test_upgrade_from_empty_twice_is_harmless(engine):
    reset_schema(engine)
    command.upgrade(alembic_config(), "head")
    command.upgrade(alembic_config(), "head")  # what every Railway deploy does
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from boards")).scalar() == 4


def test_railway_database_urls_get_the_driver_named(monkeypatch):
    assert sqlalchemy_url("postgresql://u:p@h:5432/d") == "postgresql+psycopg://u:p@h:5432/d"
    assert sqlalchemy_url("postgres://u:p@h:5432/d") == "postgresql+psycopg://u:p@h:5432/d"
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert database_url() == "postgresql+psycopg://localhost/richardshealth_dev"
