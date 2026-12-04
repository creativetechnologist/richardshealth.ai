"""Shared test set-up. Tests use their own database, emptied and rebuilt from the migrations at the start of a run.

Run from site-app/:  .venv/bin/pytest
"""
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app import db
from app.config import sqlalchemy_url

TEST_DATABASE_URL = sqlalchemy_url(os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://localhost/richardshealth_test"))
HERE = Path(__file__).resolve().parent.parent

# The tests wipe their database, so they refuse to run against one that isn't clearly a test database.
if not (make_url(TEST_DATABASE_URL).database or "").endswith("_test"):
    raise RuntimeError(f"TEST_DATABASE_URL must name a database ending in _test, not {make_url(TEST_DATABASE_URL).database!r}")


def alembic_config():
    cfg = Config(str(HERE / "alembic.ini"))
    cfg.attributes["database_url"] = TEST_DATABASE_URL
    return cfg


def reset_schema(engine):
    with engine.begin() as conn:
        conn.execute(text("drop schema public cascade"))
        conn.execute(text("create schema public"))


@pytest.fixture(scope="session")
def engine():
    eng = create_engine(TEST_DATABASE_URL)
    reset_schema(eng)
    command.upgrade(alembic_config(), "head")
    yield eng
    eng.dispose()


@pytest.fixture
def conn(engine):
    """A connection whose changes are thrown away after each test."""
    with engine.connect() as c:
        tx = c.begin()
        yield c
        tx.rollback()


@pytest.fixture
def app_on_test_db(engine, monkeypatch):
    """The app, pointed at the test database."""
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    db.engine.cache_clear()
    yield
    db.engine.cache_clear()
