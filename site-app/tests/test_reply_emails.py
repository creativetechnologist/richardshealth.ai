"""Reply emails, and turning them off."""
from tests.conftest import FROM_SITE, ORIGIN
from tests.forum_helpers import quick_posting, reply, sql, start_topic  # noqa: F401


def replies(sent):
    return [e for e in sent if e["tag"] == "reply"]


def test_the_topics_author_hears_about_a_reply(person, sent, engine):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "The sleep one is good too.").json()["post"]
    [email] = replies(sent)
    token = sql(engine, "select unsubscribe_token from users where email = 'anna@example.com'").scalar()
    off = f"{ORIGIN}/api/reply-emails/off?token={token}"
    assert email["to"] == "anna@example.com" and email["subject"] == "New reply: Love the charts"
    assert "Ben replied in “Love the charts”" in email["text"] and "The sleep one is good too." in email["text"]
    assert f"{ORIGIN}/comments/site/love-the-charts#post-{p['id']}" in email["text"] and off in email["text"]
    assert email["headers"] == {"List-Unsubscribe": f"<{off}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}


def test_no_email_for_replying_to_yourself(person, sent):
    anna = person("anna@example.com", "Anna")
    t = start_topic(anna).json()["topic"]
    reply(anna, t["id"], "Adding more")
    assert replies(sent) == []


def test_a_quoted_person_hears_too(person, sent):
    anna, ben, cat = (person("anna@example.com", "Anna"), person("ben@example.com", "Ben"),
                      person("cat@example.com", "Cat"))
    t = start_topic(anna).json()["topic"]
    bens = reply(ben, t["id"], "Me too").json()["post"]
    assert [e["to"] for e in replies(sent)] == ["anna@example.com"]
    sent.clear()
    reply(cat, t["id"], "And me", quoted_post_id=bens["id"])
    # Ben is quoted; Anna already heard about this topic less than half an hour ago
    assert [e["to"] for e in replies(sent)] == ["ben@example.com"]


def test_the_author_who_is_also_quoted_gets_one_email(person, sent):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    reply(ben, t["id"], "Quoting you", quoted_post_id=t["first_post_id"])
    assert [e["to"] for e in replies(sent)] == ["anna@example.com"]


def test_one_email_per_topic_per_half_hour(person, sent, engine):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    reply(ben, t["id"], "One")
    reply(ben, t["id"], "Two")
    assert len(replies(sent)) == 1
    sql(engine, "update reply_email_log set sent_at = now() - interval '31 minutes'")
    reply(ben, t["id"], "Three")
    assert len(replies(sent)) == 2


def test_nobody_hears_about_a_held_reply(person, sent):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    reply(ben, t["id"], "forbiddenword")
    assert replies(sent) == []


def test_no_email_with_reply_emails_off_or_a_suspended_account(person, sent, engine):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    anna.patch("/api/me", json={"reply_emails": False}, headers=FROM_SITE)
    reply(ben, t["id"], "One")
    sql(engine, "update users set reply_emails = true, banned_at = now() where email = 'anna@example.com'")
    reply(ben, t["id"], "Two")
    assert replies(sent) == []


def test_turning_reply_emails_off_from_the_email(person, engine):
    person("anna@example.com", "Anna")
    token = sql(engine, "select unsubscribe_token from users").scalar()
    visitor = person()
    page = visitor.get(f"/api/reply-emails/off?token={token}")
    assert page.status_code == 200 and "Turn off reply emails</button>" in page.text
    assert sql(engine, "select reply_emails from users").scalar() is True  # opening the link changes nothing
    done = visitor.post("/api/reply-emails/off", data={"token": token})
    assert done.status_code == 200 and "Reply emails are off" in done.text
    assert sql(engine, "select reply_emails from users").scalar() is False
    assert "Reply emails are off" in visitor.get(f"/api/reply-emails/off?token={token}").text


def test_one_click_unsubscribe_from_an_email_app(person, engine):
    person("anna@example.com", "Anna")
    token = sql(engine, "select unsubscribe_token from users").scalar()
    r = person().post(f"/api/reply-emails/off?token={token}", data={"List-Unsubscribe": "One-Click"})
    assert r.status_code == 200 and sql(engine, "select reply_emails from users").scalar() is False


def test_a_wrong_unsubscribe_link(person):
    visitor = person()
    for token in ["", "nope", "a" * 64, "<script>"]:
        assert visitor.get("/api/reply-emails/off", params={"token": token}).status_code == 404
        assert visitor.post("/api/reply-emails/off", data={"token": token}).status_code == 404


def test_everyone_gets_their_own_unsubscribe_token(person, engine):
    person("anna@example.com", "Anna")
    person("ben@example.com", "Ben")
    tokens = [t for (t,) in sql(engine, "select unsubscribe_token from users").all()]
    assert len(set(tokens)) == 2 and all(len(t) == 64 for t in tokens)
