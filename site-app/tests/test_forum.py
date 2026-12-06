"""The forum: boards, topics, replies, quotes, editing and deleting, and what each person can see."""
import pytest

from app import forum
from tests.conftest import FROM_SITE
from tests.forum_helpers import (REAL_POST_LIMITS, REAL_TOPIC_LIMITS, quick_posting, read_topic, reply, sql,  # noqa: F401
                                 start_topic)


def test_the_four_boards(person):
    r = person().get("/api/boards")
    assert [b["slug"] for b in r.json()["boards"]] == ["site", "technical", "my-health", "health-advice"]
    assert r.json()["boards"][0] == {"slug": "site", "name": "Site feedback", "url": "/comments/site", "topics": 0,
                                     "last_post_at": None, "description": r.json()["boards"][0]["description"]}


def test_visitors_can_read_but_not_post(person):
    anna = person("anna@example.com", "Anna")
    start_topic(anna)
    visitor = person()
    assert visitor.get("/api/boards/site").json()["topics"][0]["title"] == "Love the charts"
    assert start_topic(visitor).status_code == 401


def test_a_display_name_comes_first(person):
    nameless = person("anna@example.com")
    r = start_topic(nameless)
    assert r.status_code == 403 and "display name" in r.json()["error"]


def test_starting_a_topic(person):
    anna = person("anna@example.com", "Anna")
    r = start_topic(anna)
    assert r.status_code == 201 and r.json()["held"] is False and r.json()["message"] == "Your topic is up."
    t = r.json()["topic"]
    assert t["slug"] == "love-the-charts" and t["url"] == "/comments/site/love-the-charts" and t["author"] == "Anna"
    listed = person().get("/api/boards/site").json()
    assert listed["topics"][0]["posts"] == 1 and listed["topics"][0]["author"] == "Anna" and listed["pages"] == 1
    assert person().get("/api/boards").json()["boards"][0]["topics"] == 1
    page = read_topic(person(), t["url"]).json()
    assert page["topic"]["title"] == "Love the charts"
    [first] = page["posts"]
    assert first["body"] == "The weight chart is brilliant." and first["first"] is True and first["author"] == "Anna"
    assert first["mine"] is False and first["likes"] == 0 and first["held"] is False


def test_topic_addresses(person):
    anna = person("anna@example.com", "Anna")
    assert start_topic(anna).json()["topic"]["slug"] == "love-the-charts"
    assert start_topic(anna).json()["topic"]["slug"] == "love-the-charts-2"
    assert start_topic(anna, title="Café crème & charts!").json()["topic"]["slug"] == "cafe-creme-charts"
    assert start_topic(anna, board="technical").json()["topic"]["slug"] == "love-the-charts"  # each board has its own


@pytest.mark.parametrize("change, status, error", [
    ({"title": "Hi"}, 422, "Titles need"),
    ({"title": "x" * 121}, 422, "Titles need"),
    ({"body": "   "}, 422, "Posts need"),
    ({"body": "x" * 10001}, 422, "Posts need"),
    ({"website": "http://spam.example"}, 400, "try again"),
])
def test_what_a_topic_needs(person, change, status, error):
    r = start_topic(person("anna@example.com", "Anna"), **{**{"title": "Love the charts", "body": "Great"}, **change})
    assert r.status_code == status and error in r.json()["error"]


def test_unknown_boards_and_topics(person):
    visitor = person()
    assert visitor.get("/api/boards/nope").status_code == 404
    assert visitor.get("/api/boards/site/topics/nope").status_code == 404


def test_replying_and_the_newest_activity_first(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    older = start_topic(anna, title="First topic here").json()["topic"]
    start_topic(anna, title="Second topic here")
    assert [t["title"] for t in person().get("/api/boards/site").json()["topics"]] == ["Second topic here", "First topic here"]
    r = reply(ben, older["id"], "Nice one")
    assert r.status_code == 201 and r.json()["post"]["author"] == "Ben" and r.json()["post"]["mine"] is True
    assert [t["title"] for t in person().get("/api/boards/site").json()["topics"]] == ["First topic here", "Second topic here"]
    assert [p["body"] for p in read_topic(person(), older["url"]).json()["posts"]] == ["The weight chart is brilliant.", "Nice one"]


def test_quoting(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    first = t["first_post_id"]
    r = reply(ben, t["id"], "Agreed", quoted_post_id=first)
    assert r.json()["post"]["quote"] == {"post_id": first, "author": "Anna", "excerpt": "The weight chart is brilliant."}
    other = start_topic(anna, title="Another topic").json()["topic"]
    assert reply(ben, other["id"], "Wrong place", quoted_post_id=first).status_code == 422
    assert reply(ben, t["id"], "No such post", quoted_post_id=999999).status_code == 422



def test_a_link_to_a_post_opens_the_page_its_on(person, monkeypatch, engine):
    monkeypatch.setattr(forum, "POSTS_PER_PAGE", 2)
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    ids = [t["first_post_id"]] + [reply(ben, t["id"], f"Reply {i}").json()["post"]["id"] for i in range(4)]
    board, slug = t["url"].split("/")[2:4]
    where = lambda c, post: c.get(f"/api/boards/{board}/topics/{slug}", params={"post": post}).json()
    for n, post_id in enumerate(ids):
        r = where(person(), post_id)
        assert r["page"] == n // 2 + 1 and post_id in [p["id"] for p in r["posts"]]
    # a post the reader can't see (held, or another topic's) just opens the first page
    held = reply(ben, t["id"], "forbiddenword").json()["post"]["id"]
    assert where(person(), held)["page"] == 1 and where(ben, held)["page"] == 3
    other = start_topic(anna, title="Another topic").json()["topic"]
    assert where(person(), other["first_post_id"])["page"] == 1
    assert person().get(f"/api/boards/{board}/topics/{slug}", params={"post": "x"}).status_code == 422


def test_a_locked_topic(person, engine):
    anna = person("anna@example.com", "Anna")
    t = start_topic(anna).json()["topic"]
    sql(engine, "update topics set locked = true")
    r = reply(person("ben@example.com", "Ben"), t["id"])
    assert r.status_code == 403 and "closed" in r.json()["error"]


def test_pinned_topics_come_first(person, engine):
    anna = person("anna@example.com", "Anna")
    pinned = start_topic(anna, title="Read this first").json()["topic"]
    start_topic(anna, title="A newer topic")
    sql(engine, "update topics set pinned = true where id = :t", t=pinned["id"])
    topics = person().get("/api/boards/site").json()["topics"]
    assert [t["title"] for t in topics] == ["Read this first", "A newer topic"] and topics[0]["pinned"] is True


def test_a_topic_matching_the_exclusion_list_is_held(person):
    anna = person("anna@example.com", "Anna")
    r = start_topic(anna, title="About forbiddenword")
    assert r.status_code == 201 and r.json()["held"] is True and "waiting for approval" in r.json()["message"]
    t = r.json()["topic"]
    assert "forbiddenword" not in t["slug"] and t["slug"] == "topic"  # the address never carries the term
    assert person().get("/api/boards/site").json()["topics"] == []
    assert person().get("/api/boards").json()["boards"][0]["topics"] == 0
    assert read_topic(person(), t["url"]).status_code == 404
    assert read_topic(person("ben@example.com", "Ben"), t["url"]).status_code == 404
    mine = anna.get("/api/boards/site").json()["topics"]
    assert mine[0]["held"] is True and read_topic(anna, t["url"]).json()["topic"]["held"] is True
    assert person().get("/api/search", params={"q": "forbiddenword"}).json()["results"] == []


def test_a_held_opening_post_holds_the_topic(person):
    r = start_topic(person("anna@example.com", "Anna"), title="An ordinary title", body="A banned-phrase here")
    assert r.json()["held"] is True
    assert person().get("/api/boards/site").json()["topics"] == []


def test_a_reply_matching_the_exclusion_list_is_held(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    before = person().get("/api/boards/site").json()["topics"][0]["last_post_at"]
    r = reply(ben, t["id"], "Try FORBIDDENWORD")
    assert r.status_code == 201 and r.json()["held"] is True and r.json()["post"]["held"] is True
    assert [p["body"] for p in read_topic(person(), t["url"]).json()["posts"]] == ["The weight chart is brilliant."]
    assert [p["body"] for p in read_topic(anna, t["url"]).json()["posts"]] == ["The weight chart is brilliant."]
    assert [p["held"] for p in read_topic(ben, t["url"]).json()["posts"]] == [False, True]
    assert person().get("/api/boards/site").json()["topics"][0]["last_post_at"] == before


def test_hidden_posts_are_shown_to_nobody(person, engine):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    reply(ben, t["id"], "Rude words")
    sql(engine, "update posts set status = 'hidden' where body = 'Rude words'")
    for who in (person(), anna, ben):
        assert len(read_topic(who, t["url"]).json()["posts"]) == 1


def test_posting_needs_the_exclusion_list(person, monkeypatch):
    anna = person("anna@example.com", "Anna")
    monkeypatch.delenv("PUBLISH_EXCLUSIONS")
    r = start_topic(anna)
    assert r.status_code == 503 and person().get("/api/boards/site").json()["topics"] == []


def test_changes_must_come_from_the_sites_pages(person):
    anna = person("anna@example.com", "Anna")
    r = anna.post("/api/boards/site/topics", json={"title": "Love the charts", "body": "Hi"},
                  headers={"Origin": FROM_SITE["Origin"]})
    assert r.status_code == 403


def test_a_suspended_account_cant_post(person, engine):
    anna = person("anna@example.com", "Anna")
    sql(engine, "update users set banned_at = now()")
    r = start_topic(anna)
    assert r.status_code == 403 and "suspended" in r.json()["error"]


# ---- editing and deleting ------------------------------------------------------------------------------------------

def test_editing_your_own_post(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    r = anna.patch(f"/api/posts/{t['first_post_id']}", json={"body": "The weight chart is superb."}, headers=FROM_SITE)
    assert r.status_code == 200 and r.json()["post"]["body"] == "The weight chart is superb." and r.json()["post"]["edited_at"]
    r = ben.patch(f"/api/posts/{t['first_post_id']}", json={"body": "Hacked"}, headers=FROM_SITE)
    assert r.status_code == 403
    assert read_topic(person(), t["url"]).json()["posts"][0]["body"] == "The weight chart is superb."


def test_editing_a_reply_to_add_or_remove_an_excluded_term(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "Fine words").json()["post"]
    assert ben.patch(f"/api/posts/{p['id']}", json={"body": "Now forbiddenword"}, headers=FROM_SITE).json()["held"] is True
    assert len(read_topic(person(), t["url"]).json()["posts"]) == 1
    assert ben.patch(f"/api/posts/{p['id']}", json={"body": "Fine again"}, headers=FROM_SITE).json()["held"] is False
    assert [x["body"] for x in read_topic(person(), t["url"]).json()["posts"]] == ["The weight chart is brilliant.", "Fine again"]


def test_editing_the_opening_post_to_add_a_term_holds_the_whole_topic(person):
    anna = person("anna@example.com", "Anna")
    t = start_topic(anna).json()["topic"]
    anna.patch(f"/api/posts/{t['first_post_id']}", json={"body": "forbiddenword"}, headers=FROM_SITE)
    assert read_topic(person(), t["url"]).status_code == 404
    anna.patch(f"/api/posts/{t['first_post_id']}", json={"body": "All fine"}, headers=FROM_SITE)
    assert read_topic(person(), t["url"]).status_code == 200


def test_editing_a_title(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    r = anna.patch(f"/api/topics/{t['id']}", json={"title": "I love the charts"}, headers=FROM_SITE)
    assert r.json()["topic"]["title"] == "I love the charts" and r.json()["topic"]["slug"] == "love-the-charts"
    assert ben.patch(f"/api/topics/{t['id']}", json={"title": "Taken over"}, headers=FROM_SITE).status_code == 403
    assert anna.patch(f"/api/topics/{t['id']}", json={"title": "Now forbiddenword"}, headers=FROM_SITE).json()["held"] is True
    assert read_topic(person(), t["url"]).status_code == 404


def test_deleting_a_reply_leaves_a_placeholder(person, engine):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "Something I regret").json()["post"]
    anna.put(f"/api/posts/{p['id']}/like", headers=FROM_SITE)
    r = ben.delete(f"/api/posts/{p['id']}", headers=FROM_SITE)
    assert r.json() == {"ok": True, "topic_deleted": False}
    gone = read_topic(person(), t["url"]).json()["posts"][1]
    assert gone["deleted"] is True and gone["body"] is None and gone["author"] is None and gone["likes"] == 0
    assert sql(engine, "select body from posts where id = :p", p=p["id"]).scalar() == "(deleted)"  # the words are gone
    assert ben.delete(f"/api/posts/{p['id']}", headers=FROM_SITE).status_code == 404


def test_deleting_an_opening_post_nobody_replied_to_deletes_the_topic(person):
    anna = person("anna@example.com", "Anna")
    t = start_topic(anna).json()["topic"]
    assert anna.delete(f"/api/posts/{t['first_post_id']}", headers=FROM_SITE).json()["topic_deleted"] is True
    assert read_topic(person(), t["url"]).status_code == 404


def test_deleting_an_opening_post_with_replies_keeps_the_topic(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    reply(ben, t["id"])
    assert anna.delete(f"/api/posts/{t['first_post_id']}", headers=FROM_SITE).json()["topic_deleted"] is False
    posts = read_topic(person(), t["url"]).json()["posts"]
    assert posts[0]["deleted"] is True and posts[1]["body"] == "Me too"


def test_you_cant_delete_other_peoples_posts(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    assert ben.delete(f"/api/posts/{t['first_post_id']}", headers=FROM_SITE).status_code == 403


def test_deleting_an_account_keeps_topics_others_replied_to(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    reply(ben, t["id"], "Me too")
    anna.request("DELETE", "/api/me", json={"confirm": True}, headers=FROM_SITE)
    page = read_topic(person(), t["url"]).json()
    assert page["topic"]["author"] == "Deleted account" and [p["body"] for p in page["posts"]] == ["Me too"]


def test_a_topic_everyone_has_left_goes_too(person, engine):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    other = start_topic(ben, title="Bens own topic").json()["topic"]
    reply(ben, t["id"], "Me too")
    reply(anna, other["id"], "Nice")
    anna.request("DELETE", "/api/me", json={"confirm": True}, headers=FROM_SITE)
    ben.request("DELETE", "/api/me", json={"confirm": True}, headers=FROM_SITE)
    assert sql(engine, "select count(*) from topics").scalar() == 0


# ---- limits --------------------------------------------------------------------------------------------------------

def test_one_post_every_15_seconds(person, monkeypatch):
    monkeypatch.setattr(forum, "POST_LIMITS", REAL_POST_LIMITS)
    anna = person("anna@example.com", "Anna")
    t = start_topic(anna).json()["topic"]
    r = reply(anna, t["id"])
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_three_new_topics_an_hour(person, monkeypatch, engine):
    monkeypatch.setattr(forum, "TOPIC_LIMITS", REAL_TOPIC_LIMITS)
    anna = person("anna@example.com", "Anna")
    for i in range(3):
        assert start_topic(anna, title=f"Topic number {i}").status_code == 201
    assert start_topic(anna, title="Topic number 3").status_code == 429
