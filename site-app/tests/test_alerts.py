"""Alerts to Richard: an email for each new topic, reply, report and held post, linking to it in the admin.

"forbiddenword" and "banned phrase" stand in for the publishing exclusion list (see conftest.py).
"""
import pytest

from tests.conftest import FROM_SITE
from tests.forum_helpers import quick_posting, reply, start_topic  # noqa: F401
from tests.helpers import ADMIN_EMAIL

ADMIN_LINK = "https://richardshealth.ai/admin/comments?post="


def alerts(sent):
    return [e for e in sent if e["tag"] == "alert"]


@pytest.fixture
def alerts_on(sent, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN_EMAIL)


@pytest.fixture
def anna(person):
    return person("anna@example.com", "Anna")


@pytest.fixture
def ben(person):
    return person("ben@example.com", "Ben")


def test_no_alerts_until_an_address_is_set(sent, anna, ben):
    t = start_topic(anna).json()["topic"]
    reply(ben, t["id"], "Something forbiddenword")
    assert alerts(sent) == []


def test_a_new_topic_and_a_reply(alerts_on, sent, anna, ben):
    t = start_topic(anna, title="Love the charts", body="The weight chart is brilliant.").json()["topic"]
    p = reply(ben, t["id"], "Me too").json()["post"]
    new_topic, new_reply = alerts(sent)
    assert new_topic["to"] == ADMIN_EMAIL and new_topic["subject"] == "New topic: Love the charts"
    assert "Anna started a topic in Site comments" in new_topic["text"]
    assert "The weight chart is brilliant." in new_topic["text"]
    assert ADMIN_LINK + str(t["first_post_id"]) in new_topic["text"]
    assert new_reply["subject"] == "New reply: Love the charts" and "Ben replied" in new_reply["text"]
    assert f"https://richardshealth.ai{t['url']}#post-{p['id']}" in new_reply["text"]


def test_alert_email_sends_them_somewhere_else(alerts_on, sent, anna, monkeypatch):
    monkeypatch.setenv("ALERT_EMAIL", "alerts@example.com")
    start_topic(anna)
    assert [e["to"] for e in alerts(sent)] == ["alerts@example.com"]


def test_a_held_post_never_has_its_words_in_the_email(alerts_on, sent, anna, ben):
    t = start_topic(anna, title="About forbiddenword", body="Thoughts on the banned phrase here").json()["topic"]
    start_topic(ben, title="Fine title", body="More forbiddenword")
    a, b = alerts(sent)
    for email in (a, b):
        assert email["subject"] == "A post is waiting for approval"
        everything = email["subject"] + email["text"] + (email["html"] or "")
        assert "forbiddenword" not in everything and "banned phrase" not in everything
        assert "Fine title" not in everything  # nor its topic's title
    assert "Anna started a topic in Site comments" in a["text"] and ADMIN_LINK + str(t["first_post_id"]) in a["text"]


def test_an_edit_that_holds_a_post(alerts_on, sent, anna, ben):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "Me too").json()["post"]
    sent.clear()
    ben.patch(f"/api/posts/{p['id']}", json={"body": "Me too, nicely"}, headers=FROM_SITE)
    assert alerts(sent) == []  # edits that stay live don't send alerts
    ben.patch(f"/api/posts/{p['id']}", json={"body": "Me too, forbiddenword"}, headers=FROM_SITE)
    [email] = alerts(sent)
    assert email["subject"] == "A post is waiting for approval" and "Ben edited a post" in email["text"]
    assert "forbiddenword" not in email["text"]
    anna.patch(f"/api/topics/{t['id']}", json={"title": "Now about forbiddenword"}, headers=FROM_SITE)
    assert len(alerts(sent)) == 2 and "forbiddenword" not in alerts(sent)[1]["text"]


def test_a_report(alerts_on, sent, anna, ben, person):
    t = start_topic(anna).json()["topic"]
    sent.clear()
    ben.post(f"/api/posts/{t['first_post_id']}/reports", json={"reason": "Looks like spam"}, headers=FROM_SITE)
    person().post(f"/api/posts/{t['first_post_id']}/reports", json={"reason": "It mentions forbiddenword"},
                  headers=FROM_SITE)
    by_ben, by_someone = alerts(sent)
    assert by_ben["subject"] == "A post has been reported"
    assert "Ben reported a post by Anna in “Love the charts” (Site comments)" in by_ben["text"]
    assert "Their reason: Looks like spam" in by_ben["text"]
    assert ADMIN_LINK + str(t["first_post_id"]) in by_ben["text"]
    assert "Someone who isn’t signed in reported" in by_someone["text"]
    assert "forbiddenword" not in by_someone["text"] and "isn’t in this email" in by_someone["text"]


def test_richards_own_posts_dont_alert_him(admin, sent, anna):
    t = start_topic(anna).json()["topic"]
    sent.clear()
    reply(admin, t["id"], "Thanks, Anna")
    assert alerts(sent) == []


def test_a_failed_alert_doesnt_stop_the_post(alerts_on, sent, anna, monkeypatch):
    from app import mail

    def broken(*args, **kwargs):
        raise RuntimeError("Postmark is down")
    monkeypatch.setattr(mail, "send", broken)
    r = start_topic(anna)
    assert r.status_code == 201
