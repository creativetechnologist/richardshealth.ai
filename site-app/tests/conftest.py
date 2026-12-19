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
from app.config import SIGN_IN_PROVIDERS, sqlalchemy_url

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


ORIGIN = "https://richardshealth.ai"
# made-up words standing in for the publishing exclusion list (the real terms never go in the repo)
TEST_TERMS = "# test terms\nforbiddenword\nbanned phrase\n"
FROM_SITE = {"Origin": ORIGIN, "X-Requested-With": "richardshealth"}
PEOPLE_TABLES = ("users, login_links, sessions, identities, topics, posts, likes, reports, reply_email_log, admin_log, "
                 "sign_in_starts, site_errors, visits, newsletter_subscribers, redirects, redirect_uses")
# settings a test turns on itself when it needs them (dev.sh may have set them in the shell)
PROVIDER_SETTINGS = tuple(f"{p.upper()}_CLIENT_{part}" for p in SIGN_IN_PROVIDERS for part in ("ID", "SECRET"))
SETTINGS_OFF = ("SITE_APP_DEV", "POSTMARK_SERVER_TOKEN", "PUBLISH_EXCLUSIONS_FILE", "MAIL_FROM", "ADMIN_EMAIL",
                "ALERT_EMAIL") + PROVIDER_SETTINGS


@pytest.fixture
def sent(app_on_test_db, engine, monkeypatch):
    """The hosted site's settings, with emails caught in a list instead of sent. Tables are emptied afterwards."""
    for name in SETTINGS_OFF:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SITE_ORIGIN", ORIGIN)
    monkeypatch.setenv("PUBLISH_EXCLUSIONS", TEST_TERMS)
    from app import alerts, errors, mail
    monkeypatch.setattr(alerts, "_last_failure", {})  # each test starts with no failure emails held back
    monkeypatch.setattr(errors, "_last_email", 0.0)  # nor error emails
    monkeypatch.setattr(errors, "_reports", {})
    from app import visits
    monkeypatch.setattr(visits, "_seen", {})
    emails = []
    monkeypatch.setattr(mail, "send", lambda to, subject, text, html=None, tag=None, headers=None: emails.append(
        {"to": to, "subject": subject, "text": text, "html": html, "tag": tag, "headers": headers}))
    yield emails
    with engine.begin() as conn:
        conn.execute(text(f"truncate {PEOPLE_TABLES} restart identity cascade"))
        clear_audit_log(conn)


def clear_audit_log(conn):
    """The audit log refuses to be emptied (0008), except like this, between tests."""
    conn.execute(text("set local audit.forgetting = 'on'"))
    conn.execute(text("truncate audit_log restart identity"))


@pytest.fixture
def client(sent):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, base_url="https://testserver") as c:
        yield c


@pytest.fixture
def person(sent):
    """Makes a separate browser for each person: person("anna@example.com", "Anna") signs in and picks a name."""
    from fastapi.testclient import TestClient
    from app.main import app
    from tests.helpers import sign_in
    browsers = []

    def make(email=None, name=None):
        c = TestClient(app, base_url="https://testserver")
        c.__enter__()
        browsers.append(c)
        if email:
            sign_in(c, sent, email)
            if name:
                assert c.patch("/api/me", json={"display_name": name}, headers=FROM_SITE).status_code == 200
        return c
    yield make
    for c in browsers:
        c.__exit__(None, None, None)


def fake_providers(monkeypatch, switched_on):
    from app import oauth
    from tests.helpers import ADMIN_EMAIL, CLIENT_IDS, SECRETS, FakeProviders
    for p in switched_on:
        monkeypatch.setenv(f"{p.upper()}_CLIENT_ID", CLIENT_IDS[p])
        monkeypatch.setenv(f"{p.upper()}_CLIENT_SECRET", SECRETS[p])
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN_EMAIL)
    fake = FakeProviders()
    monkeypatch.setattr(oauth, "post_form", fake.post_form)
    monkeypatch.setattr(oauth, "get_json", fake.get_json)
    return fake


@pytest.fixture
def google(sent, monkeypatch):
    """Google sign-in switched on, with Google's token endpoint faked, and ADMIN_EMAIL set."""
    return fake_providers(monkeypatch, ["google"])


@pytest.fixture
def providers(sent, monkeypatch):
    """Every way to sign in switched on, with the providers faked, and ADMIN_EMAIL set."""
    return fake_providers(monkeypatch, SIGN_IN_PROVIDERS)


@pytest.fixture
def admin(person, google):
    """A browser signed in to the admin: Google, with the ADMIN_EMAIL account, named Richard."""
    from tests.helpers import ADMIN_EMAIL, google_sign_in
    c = person()
    assert google_sign_in(c, google, ADMIN_EMAIL, "google-richard").status_code == 303
    assert c.patch("/api/me", json={"display_name": "Richard"}, headers=FROM_SITE).status_code == 200
    return c
