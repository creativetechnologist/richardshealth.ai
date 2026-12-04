from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)


def test_health_ok(app_on_test_db):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "database": "ok"}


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
