from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)


def test_health_ok(app_on_test_db, monkeypatch):
    for name in ("POSTMARK_SERVER_TOKEN", "SITE_APP_DEV", "PUBLISH_EXCLUSIONS", "PUBLISH_EXCLUSIONS_FILE"):
        monkeypatch.delenv(name, raising=False)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "database": "ok", "email": "not set", "exclusion_list": "not set"}


def test_health_says_what_is_set_up_but_not_the_settings(app_on_test_db, monkeypatch):
    monkeypatch.setenv("POSTMARK_SERVER_TOKEN", "secret-token")
    monkeypatch.setenv("PUBLISH_EXCLUSIONS", "forbiddenword")
    r = client.get("/api/health")
    assert r.json()["email"] == "postmark" and r.json()["exclusion_list"] == "set"
    assert "secret-token" not in r.text and "forbiddenword" not in r.text


def test_health_when_database_unreachable(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost:1/nothing_here?connect_timeout=1")
    db.engine.cache_clear()
    try:
        r = client.get("/api/health")
    finally:
        db.engine.cache_clear()
    assert r.status_code == 503
    assert r.json()["ok"] is False


def test_no_public_api_docs():
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
