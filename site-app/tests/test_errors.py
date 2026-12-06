"""Error watching: browser errors posted by errors.js, unexpected errors in the app, and the admin's Errors section."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import FROM_SITE
from tests.helpers import ADMIN_EMAIL

BOOM = "/api/test-only-boom"


def report(c, ip="203.0.113.9", **changes):
    body = {"message": "TypeError: Cannot read properties of undefined (reading 'weight')", "source": "/charts.js",
            "line": 120, "column": 7, "stack": "TypeError: ...\n    at draw (/charts.js:120:7)", "page": "/withings-scale"}
    body.update(changes)
    return c.post("/api/errors", json=body, headers=dict(FROM_SITE, **{"X-Client-IP": ip, "User-Agent": "TestBrowser/1"}))


def rows(engine):
    with engine.connect() as conn:
        return conn.execute(text("select * from site_errors order by id")).mappings().all()


def error_emails(sent):
    return [e for e in sent if e["tag"] == "error"]


@pytest.fixture
def alerts_on(sent, monkeypatch):
    monkeypatch.setenv("ALERT_EMAIL", ADMIN_EMAIL)


@pytest.fixture
def boom(sent):
    """A route that fails, and a browser that gets the app's answer instead of the test seeing the exception."""
    from app.main import app

    def fail():
        raise RuntimeError("the weight table is missing for anna@example.com")
    app.add_api_route(BOOM, fail, methods=["GET"])
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as c:
        yield c
    app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", None) != BOOM]


# ---- browser errors ------------------------------------------------------------------------------------------------

def test_a_browser_error_is_recorded_and_emailed_once(client, engine, sent, alerts_on):
    assert report(client).status_code == 204
    assert report(client).status_code == 204
    (row,) = rows(engine)
    assert row["kind"] == "browser" and row["count"] == 2 and row["location"] == "/charts.js:120:7"
    assert row["page"] == "/withings-scale" and row["browser"] == "TestBrowser/1" and row["resolved_at"] is None
    (email,) = error_emails(sent)
    assert email["to"] == ADMIN_EMAIL and email["subject"].startswith("New error in a visitor’s browser")
    assert f"/admin/errors?error={row['id']}" in email["text"]


def test_only_from_the_sites_pages(client, engine):
    r = client.post("/api/errors", json={"message": "x"}, headers={"Origin": "https://elsewhere.example"})
    assert r.status_code == 403
    assert rows(engine) == []


def test_no_query_strings_or_email_addresses_are_kept(client, engine):
    report(client, message="Failed for anna@example.com", page="https://richardshealth.ai/comments?token=secret#x",
           source="https://richardshealth.ai/app.js?v=3")
    (row,) = rows(engine)
    assert row["message"] == "Failed for [email]"
    assert row["page"] == "/comments" and row["location"] == "/app.js:120:7"


def test_long_numbers_dont_make_a_new_error(client, engine):
    report(client, message="No post 12345")
    report(client, message="No post 67890")
    assert [r["count"] for r in rows(engine)] == [2]


def test_one_connection_can_only_send_so_many(client, engine):
    for i in range(25):
        report(client, message=f"Error number {chr(65 + i)}")
    assert len(rows(engine)) == 20
    report(client, ip="198.51.100.1", message="From somewhere else")
    assert len(rows(engine)) == 21


def test_new_kinds_stop_at_the_most_open(client, engine, monkeypatch):
    from app import errors
    monkeypatch.setattr(errors, "MOST_OPEN", 2)
    for word in ("One", "Two", "Three"):
        report(client, message=word)
    report(client, message="One")
    assert [(r["message"], r["count"]) for r in rows(engine)] == [("One", 2), ("Two", 1)]


def test_emails_are_spaced_out(client, sent, alerts_on):
    report(client, message="First")
    report(client, message="Second")
    assert len(error_emails(sent)) == 1


# ---- server errors -------------------------------------------------------------------------------------------------

def test_an_unexpected_error_gets_a_plain_answer_and_is_recorded(boom, engine, sent, alerts_on):
    r = boom.get(BOOM)
    assert r.status_code == 500 and "error" in r.json() and "weight table" not in r.text
    (row,) = rows(engine)
    assert row["kind"] == "server" and row["location"] == f"GET {BOOM}"
    assert row["message"] == "RuntimeError: the weight table is missing for [email]"
    assert "anna@example.com" not in (row["stack"] or "") and "test_errors.py" in row["stack"]
    assert error_emails(sent) == []  # main.py's own failure email covers it


# ---- the admin -----------------------------------------------------------------------------------------------------

def test_the_admin_lists_and_marks_errors_fixed(admin, client, engine, sent, alerts_on, monkeypatch):
    report(client)
    me = admin.get("/api/admin/me").json()
    assert me["counts"]["errors"] == 1
    (e,) = admin.get("/api/admin/errors").json()["errors"]
    assert e["count"] == 1 and e["message"].startswith("TypeError")

    r = admin.post(f"/api/admin/errors/{e['id']}/fixed", json={}, headers=FROM_SITE)
    assert r.status_code == 200 and r.json()["open"] == 0
    assert admin.get("/api/admin/errors").json()["errors"] == []
    assert len(admin.get("/api/admin/errors?show=fixed").json()["errors"]) == 1

    # it happens again: back on the open list, with an email
    from app import errors
    monkeypatch.setattr(errors, "_last_email", 0.0)  # as if the first email was over 10 minutes ago
    sent.clear()
    report(client)
    (again,) = admin.get("/api/admin/errors").json()["errors"]
    assert again["count"] == 2 and again["resolved_at"] is None
    assert error_emails(sent)[0]["subject"].startswith("An error is back")

    assert admin.delete(f"/api/admin/errors/{e['id']}", headers=FROM_SITE).status_code == 200
    assert rows(engine) == []
    actions = [x["action"] for x in admin.get("/api/admin/log").json()["entries"]]
    assert actions == ["error.delete", "error.fixed"]


def test_nobody_else_sees_errors(person, client):
    report(client)
    assert person().get("/api/admin/errors").status_code == 401
    assert person().post("/api/admin/errors/1/fixed", headers=FROM_SITE).status_code == 401
