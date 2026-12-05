from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)


def test_health_ok(app_on_test_db, monkeypatch):
    for name in ("POSTMARK_SERVER_TOKEN", "SITE_APP_DEV", "PUBLISH_EXCLUSIONS", "PUBLISH_EXCLUSIONS_FILE",
                 "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "ADMIN_EMAIL", "ALERT_EMAIL"):
        monkeypatch.delenv(name, raising=False)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "database": "ok", "email": "not set", "exclusion_list": "not set",
                        "google": "not set", "admin": "not set", "alerts": "not set"}


def test_health_says_what_is_set_up_but_not_the_settings(app_on_test_db, monkeypatch):
    monkeypatch.setenv("POSTMARK_SERVER_TOKEN", "secret-token")
    monkeypatch.setenv("PUBLISH_EXCLUSIONS", "forbiddenword")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id-123")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret-456")
    monkeypatch.setenv("ADMIN_EMAIL", "richard@example.com")
    r = client.get("/api/health")
    assert r.json()["email"] == "postmark" and r.json()["exclusion_list"] == "set"
    assert r.json()["google"] == "set" and r.json()["admin"] == "set" and r.json()["alerts"] == "set"
    for secret in ("secret-token", "forbiddenword", "client-id-123", "client-secret-456", "richard@example.com"):
        assert secret not in r.text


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
