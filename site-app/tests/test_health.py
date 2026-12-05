from fastapi.testclient import TestClient

from app import db
from app.main import app
from tests.conftest import SETTINGS_OFF

client = TestClient(app)


def test_health_ok(app_on_test_db, monkeypatch):
    for name in SETTINGS_OFF + ("PUBLISH_EXCLUSIONS",):
        monkeypatch.delenv(name, raising=False)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "database": "ok", "email": "not set", "exclusion_list": "not set",
                        "google": "not set", "microsoft": "not set", "linkedin": "not set", "facebook": "not set",
                        "admin": "not set", "alerts": "not set"}


def test_health_says_what_is_set_up_but_not_the_settings(app_on_test_db, monkeypatch):
    for name in SETTINGS_OFF:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("POSTMARK_SERVER_TOKEN", "secret-token")
    monkeypatch.setenv("PUBLISH_EXCLUSIONS", "forbiddenword")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id-123")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret-456")
    monkeypatch.setenv("FACEBOOK_CLIENT_ID", "facebook-id-789")
    monkeypatch.setenv("FACEBOOK_CLIENT_SECRET", "facebook-secret-012")
    monkeypatch.setenv("ADMIN_EMAIL", "richard@example.com")
    r = client.get("/api/health")
    assert r.json()["email"] == "postmark" and r.json()["exclusion_list"] == "set"
    assert r.json()["google"] == "set" and r.json()["admin"] == "set" and r.json()["alerts"] == "set"
    assert r.json()["facebook"] == "set" and r.json()["microsoft"] == "not set"
    for secret in ("secret-token", "forbiddenword", "client-id-123", "client-secret-456", "richard@example.com",
                   "facebook-id-789", "facebook-secret-012"):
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
