"""The signed-in person's own account: display name, reply emails, deleting it."""
import pytest
from sqlalchemy import text

from tests.conftest import FROM_SITE, ORIGIN
from tests.helpers import sign_in


def change(client, **body):
    return client.patch("/api/me", json=body, headers=FROM_SITE)


def test_signed_out(client):
    assert client.get("/api/me").json() == {"signed_in": False}
    assert change(client, display_name="Anna").status_code == 401


def test_choosing_a_display_name(client, sent):
    sign_in(client, sent)
    r = change(client, display_name="  Anna   Lee ")
    assert r.status_code == 200
    assert r.json()["display_name"] == "Anna Lee" and r.json()["needs_display_name"] is False
    assert client.get("/api/me").json()["display_name"] == "Anna Lee"


@pytest.mark.parametrize("name, error", [
    ("A", "between 2 and 40"),
    ("x" * 41, "between 2 and 40"),
    ("Anna <b>", "letters, numbers, spaces"),
    ("1234", "letters, numbers, spaces"),
    ("Richard", "different name"),
    ("R.i.c.h.a.r.d", "different name"),
    ("Richard Smith", "different name"),
    ("Admin", "different name"),
    ("My forbiddenword", "different name"),
    ("BANNED-phrase fan", "different name"),
])
def test_names_that_are_refused(client, sent, name, error):
    sign_in(client, sent)
    r = change(client, display_name=name)
    assert r.status_code == 422 and error in r.json()["error"]
    assert client.get("/api/me").json()["display_name"] is None


def test_a_word_containing_a_term_is_fine(client, sent):
    sign_in(client, sent)
    assert change(client, display_name="Forbiddenwordy").status_code == 200


def test_names_are_unique_whatever_the_capitals(client, sent):
    sign_in(client, sent)
    change(client, display_name="Anna")
    client.cookies.clear()
    sign_in(client, sent, "ben@example.com")
    r = change(client, display_name="aNNA")
    assert r.status_code == 409 and "taken" in r.json()["error"]


def test_keeping_your_own_name_with_new_capitals(client, sent):
    sign_in(client, sent)
    change(client, display_name="anna")
    assert change(client, display_name="Anna").json()["display_name"] == "Anna"


def test_names_cant_be_checked_without_the_exclusion_list(client, sent, monkeypatch):
    sign_in(client, sent)
    monkeypatch.delenv("PUBLISH_EXCLUSIONS")
    r = change(client, display_name="Anna")
    assert r.status_code == 503
    assert client.get("/api/me").json()["display_name"] is None


def test_turning_reply_emails_off_and_on(client, sent):
    sign_in(client, sent)
    assert change(client, reply_emails=False).json()["reply_emails"] is False
    assert change(client, reply_emails=True).json()["reply_emails"] is True


def test_changes_must_come_from_the_sites_pages(client, sent):
    sign_in(client, sent)
    assert client.patch("/api/me", json={"display_name": "Anna"}, headers={"Origin": ORIGIN}).status_code == 403
    assert client.patch("/api/me", json={"display_name": "Anna"},
                        headers={"Origin": "https://evil.example", "X-Requested-With": "richardshealth"}).status_code == 403


def test_deleting_your_account(client, sent, engine):
    sign_in(client, sent)
    change(client, display_name="Anna")
    with engine.begin() as conn:
        uid = conn.execute(text("select id from users")).scalar()
        topic = conn.execute(text("insert into topics (board_id, user_id, title, slug) "
                                  "values (1, :u, 'Hello', 'hello') returning id"), {"u": uid}).scalar()
        conn.execute(text("insert into posts (topic_id, user_id, body) values (:t, :u, 'Love the charts')"),
                     {"t": topic, "u": uid})
    assert client.request("DELETE", "/api/me", json={}, headers=FROM_SITE).status_code == 422  # not confirmed
    r = client.request("DELETE", "/api/me", json={"confirm": True}, headers=FROM_SITE)
    assert r.status_code == 200 and 'hd_session=""' in r.headers["Set-Cookie"]
    with engine.connect() as conn:
        for table in ("users", "sessions", "posts", "login_links"):
            assert conn.execute(text(f"select count(*) from {table}")).scalar() == 0, table
    assert client.get("/api/me").json() == {"signed_in": False}
