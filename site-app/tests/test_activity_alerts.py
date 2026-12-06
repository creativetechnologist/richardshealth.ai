"""Activity and failure emails to Richard (app/alerts.py): sign-ups, account changes, likes, edits and deletions,
and anything that goes wrong signing in or posting.

"forbiddenword" stands in for the publishing exclusion list (see conftest.py).
"""
import pytest
from sqlalchemy import text

from app import mail
from tests.conftest import FROM_SITE
from tests.forum_helpers import quick_posting, reply, start_topic  # noqa: F401
from tests.helpers import ADMIN_EMAIL, ask_for_link, google_sign_in, press_sign_in, sign_in, token_in


def activity(sent):
    return [e for e in sent if e["tag"] == "activity"]


def failures(sent):
    return [e for e in sent if e["tag"] == "failure"]


@pytest.fixture
def alerts_on(sent, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN_EMAIL)


@pytest.fixture
def anna(person):
    return person("anna@example.com", "Anna")


@pytest.fixture
def ben(person):
    return person("ben@example.com", "Ben")


def test_nothing_until_an_address_is_set(sent, person):
    person("anna@example.com", "Anna")
    assert activity(sent) == [] and failures(sent) == []


def test_a_sign_up_by_email_link_and_choosing_a_name(alerts_on, sent, person):
    c = person("anna@example.com")
    [new] = activity(sent)
    assert new["to"] == ADMIN_EMAIL and new["subject"] == "New sign-up: anna@example.com"
    assert "by email link" in new["text"] and "/admin/users?user=" in new["text"]
    c.patch("/api/me", json={"display_name": "Anna"}, headers=FROM_SITE)
    assert activity(sent)[-1]["subject"] == "Sign-up finished: Anna"
    c.patch("/api/me", json={"display_name": "Anna B"}, headers=FROM_SITE)
    assert activity(sent)[-1]["subject"] == "Display name changed: Anna B"
    assert "from “Anna” to “Anna B”" in activity(sent)[-1]["text"]


def test_signing_in_again_is_not_a_sign_up(alerts_on, sent, person):
    c = person("anna@example.com")
    sent.clear()
    sign_in(c, sent, "anna@example.com")
    assert activity(sent) == []


def test_a_sign_up_with_google(alerts_on, sent, person, google):
    assert google_sign_in(person(), google, "anna@example.com").status_code == 303
    [new] = activity(sent)
    assert new["subject"] == "New sign-up: anna@example.com" and "with Google" in new["text"]


def test_richards_own_actions_send_nothing(admin, sent, anna):
    sent.clear()
    t = start_topic(anna).json()["topic"]
    sent.clear()
    admin.put(f"/api/posts/{t['first_post_id']}/like", headers=FROM_SITE)
    admin.patch("/api/me", json={"display_name": "Richard S"}, headers=FROM_SITE)
    assert activity(sent) == []


def test_reply_emails_on_and_off(alerts_on, sent, anna):
    sent.clear()
    anna.patch("/api/me", json={"reply_emails": False}, headers=FROM_SITE)
    anna.patch("/api/me", json={"reply_emails": False}, headers=FROM_SITE)  # no change, no email
    [off] = activity(sent)
    assert off["subject"] == "Reply emails turned off: Anna"


def test_likes_and_unlikes(alerts_on, sent, anna, ben):
    t = start_topic(anna, title="Love the charts", body="The weight chart is brilliant.").json()["topic"]
    sent.clear()
    pid = t["first_post_id"]
    ben.put(f"/api/posts/{pid}/like", headers=FROM_SITE)
    ben.put(f"/api/posts/{pid}/like", headers=FROM_SITE)  # already liked: no second email
    ben.delete(f"/api/posts/{pid}/like", headers=FROM_SITE)
    liked, unliked = activity(sent)
    assert liked["subject"] == "Ben liked a post: Love the charts"
    assert "Ben liked Anna’s post in “Love the charts”. It now has 1 like." in liked["text"]
    assert "The weight chart is brilliant." in liked["text"] and f"/admin/comments?post={pid}" in liked["text"]
    assert unliked["subject"] == "Ben unliked a post: Love the charts" and "0 likes" in unliked["text"]


def test_edits_and_renames(alerts_on, sent, anna):
    t = start_topic(anna, title="Love the charts").json()["topic"]
    sent.clear()
    anna.patch(f"/api/posts/{t['first_post_id']}", json={"body": "Changed my mind, nicely"}, headers=FROM_SITE)
    anna.patch(f"/api/topics/{t['id']}", json={"title": "Like the charts"}, headers=FROM_SITE)
    edited, renamed = activity(sent)
    assert edited["subject"] == "Edited: Love the charts" and "Changed my mind, nicely" in edited["text"]
    assert renamed["subject"] == "Topic renamed: Like the charts"
    # an edit that holds the post sends the existing approval alert, never an activity email with its words
    sent.clear()
    anna.patch(f"/api/posts/{t['first_post_id']}", json={"body": "Now forbiddenword"}, headers=FROM_SITE)
    assert activity(sent) == [] and all("forbiddenword" not in e["text"] for e in sent)


def test_deleting_posts_never_sends_their_words(alerts_on, sent, anna, ben):
    t = start_topic(anna, title="Love the charts").json()["topic"]
    p = reply(ben, t["id"], "Secret words here").json()["post"]
    sent.clear()
    ben.delete(f"/api/posts/{p['id']}", headers=FROM_SITE)
    [gone] = activity(sent)
    assert gone["subject"] == "Post deleted: Love the charts" and "Secret words" not in gone["text"]


def test_deleting_an_account(alerts_on, sent, anna):
    start_topic(anna)
    sent.clear()
    anna.request("DELETE", "/api/me", json={"confirm": True}, headers=FROM_SITE)
    [gone] = activity(sent)
    assert gone["subject"] == "Account deleted: Anna" and "anna@example.com" in gone["text"]
    assert "1 post," in gone["text"]


def test_a_suspended_account_trying_to_sign_in(alerts_on, sent, person, engine):
    c = person("anna@example.com", "Anna")
    with engine.begin() as conn:
        conn.execute(text("update users set banned_at = now() where email = 'anna@example.com'"))
    sent.clear()
    ask_for_link(c, "anna@example.com")
    press_sign_in(c, token_in(sent[-1]))
    assert activity(sent)[-1]["subject"] == "A suspended account tried to sign in"


def test_a_sign_in_email_that_doesnt_send(alerts_on, sent, client, monkeypatch):
    calls = []

    def broken(to, subject, text, html=None, tag=None, headers=None):
        calls.append((to, subject, tag))
        if tag == "sign-in":
            raise RuntimeError("Postmark answered 500")
    monkeypatch.setattr(mail, "send", broken)
    assert ask_for_link(client, "anna@example.com").status_code == 502
    assert ask_for_link(client, "anna@example.com").status_code == 502
    # one failure email, not one per attempt
    assert [c for c in calls if c[2] == "failure"] == [
        (ADMIN_EMAIL, "Something went wrong: a sign-in email didn’t send", "failure")]


def test_too_many_links(alerts_on, sent, client, monkeypatch):
    from app import auth
    from datetime import timedelta
    monkeypatch.setattr(auth, "LIMITS", [("email", timedelta(minutes=15), 1)])
    ask_for_link(client, "anna@example.com")
    assert ask_for_link(client, "anna@example.com").status_code == 429
    [f] = failures(sent)
    assert f["subject"] == "Something went wrong: too many sign-in links" and "anna@example.com" in f["text"]


def test_google_failing(alerts_on, sent, person, google):
    google.fail = "google answered 400: invalid_client"
    google_sign_in(person(), google)
    [f] = failures(sent)
    assert f["subject"] == "Something went wrong: Google sign-in failed" and "invalid_client" in f["text"]


def test_saying_no_to_google_is_not_a_failure(alerts_on, sent, person, google):
    from tests.helpers import start_google
    c = person()
    _, asked = start_google(c)
    c.get("/api/auth/google/callback", params={"error": "access_denied", "state": asked["state"]})
    assert failures(sent) == []


def test_posting_without_the_exclusion_list(alerts_on, sent, anna, monkeypatch):
    monkeypatch.delenv("PUBLISH_EXCLUSIONS")
    assert start_topic(anna).status_code == 503
    [f] = failures(sent)
    assert f["subject"] == "Something went wrong: posting isn’t switched on" and "PUBLISH_EXCLUSIONS" in f["text"]


def test_an_unexpected_error(alerts_on, sent, anna, ben, monkeypatch):
    from fastapi.testclient import TestClient
    from app import forum
    from app.main import app
    t = start_topic(anna).json()["topic"]
    sent.clear()

    def boom(*args, **kwargs):
        raise ValueError("something with private details")
    monkeypatch.setattr(forum, "like_count", boom)
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as c:
        c.cookies = ben.cookies
        r = c.put(f"/api/posts/{t['first_post_id']}/like", headers=FROM_SITE)
    assert r.status_code == 500
    [f] = failures(sent)
    assert f["subject"] == "Something went wrong: an unexpected error"
    assert "ValueError" in f["text"] and "private details" not in f["text"] and "/admin/errors" in f["text"]
    assert [e for e in sent if e["tag"] == "error"] == []  # errors.py records it without a second email
