"""Likes, reports and search."""
from app import forum
from tests.conftest import FROM_SITE
from tests.forum_helpers import quick_posting, read_topic, reply, sql, start_topic  # noqa: F401


def like(c, post_id):
    return c.put(f"/api/posts/{post_id}/like", headers=FROM_SITE)


def report(c, post_id, reason="This is rude", **extra):
    return c.post(f"/api/posts/{post_id}/reports", json={"reason": reason, **extra}, headers=FROM_SITE)


def search(c, q, **params):
    return c.get("/api/search", params={"q": q, **params})


def test_liking_and_unliking(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    first = t["first_post_id"]
    assert like(ben, first).json() == {"likes": 1, "liked": True}
    assert like(ben, first).json() == {"likes": 1, "liked": True}  # twice is still one
    assert read_topic(ben, t["url"]).json()["posts"][0]["liked"] is True
    assert read_topic(person(), t["url"]).json()["posts"][0] == {**read_topic(person(), t["url"]).json()["posts"][0],
                                                                 "likes": 1, "liked": False}
    assert ben.delete(f"/api/posts/{first}/like", headers=FROM_SITE).json() == {"likes": 0, "liked": False}


def test_who_can_like_what(person, engine):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    assert like(anna, t["first_post_id"]).status_code == 422  # your own
    assert like(person(), t["first_post_id"]).status_code == 401  # signed out
    held = reply(anna, t["id"], "forbiddenword").json()["post"]
    assert like(ben, held["id"]).status_code == 404
    sql(engine, "update users set banned_at = now() where email = 'ben@example.com'")
    assert like(ben, t["first_post_id"]).status_code == 403


def test_reporting_a_post(person, engine):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna).json()["topic"]
    r = report(ben, t["first_post_id"], "Spam link")
    assert r.status_code == 201 and "Richard will look at it within 2 days" in r.json()["message"]
    again = report(ben, t["first_post_id"], "Still spam")
    assert again.status_code == 200 and "already reported" in again.json()["message"]
    assert report(person(), t["first_post_id"], "Not nice").status_code == 201  # visitors can report too
    rows = sql(engine, "select reporter_id is not null, reason from reports order by id").all()
    assert rows == [(True, "Spam link"), (False, "Not nice")]


def test_what_a_report_needs(person):
    anna = person("anna@example.com", "Anna")
    t = start_topic(anna).json()["topic"]
    assert report(person(), t["first_post_id"], "x").status_code == 422
    assert report(person(), t["first_post_id"], "y" * 1001).status_code == 422
    assert report(person(), t["first_post_id"], "Spam", website="bot").status_code == 400
    assert report(person(), 999999).status_code == 404


def test_reports_from_one_connection_are_limited(person):
    anna = person("anna@example.com", "Anna")
    t = start_topic(anna).json()["topic"]
    visitor = person()
    for _ in range(10):
        r = visitor.post(f"/api/posts/{t['first_post_id']}/reports", json={"reason": "Spam"},
                         headers={**FROM_SITE, "X-Client-IP": "203.0.113.5"})
        assert r.status_code == 201
    r = visitor.post(f"/api/posts/{t['first_post_id']}/reports", json={"reason": "Spam"},
                     headers={**FROM_SITE, "X-Client-IP": "203.0.113.5"})
    assert r.status_code == 429


def test_search_finds_words_in_posts(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna, title="My daily routine", body="I started walking every morning.").json()["topic"]
    reply(ben, t["id"], "The sleep charts are clear.")
    r = search(person(), "walk")
    [hit] = r.json()["results"]
    assert hit["topic"] == "My daily routine" and hit["board"] == "Site comments" and hit["author"] == "Anna"
    assert hit["url"] == f"{t['url']}#post-{t['first_post_id']}"
    assert {"text": "walking", "match": True} in hit["excerpt"]
    # a snippet of the post (search trims short words and punctuation at its edges)
    assert "".join(piece["text"] for piece in hit["excerpt"]) in "I started walking every morning."


def test_search_finds_topics_by_title(person):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna, title="Questions about sleep", body="Anything at all").json()["topic"]
    reply(ben, t["id"], "Nothing to see")
    [hit] = search(person(), "sleep").json()["results"]
    assert hit["post_id"] == t["first_post_id"]  # the opening post stands for the topic


def test_search_leaves_out_held_hidden_and_deleted_posts(person, engine):
    anna, ben = person("anna@example.com", "Anna"), person("ben@example.com", "Ben")
    t = start_topic(anna, title="Charts", body="Nothing here").json()["topic"]
    reply(ben, t["id"], "pineapple and forbiddenword")
    hidden = reply(ben, t["id"], "pineapple hidden").json()["post"]
    sql(engine, "update posts set status = 'hidden' where id = :p", p=hidden["id"])
    gone = reply(ben, t["id"], "pineapple deleted").json()["post"]
    ben.delete(f"/api/posts/{gone['id']}", headers=FROM_SITE)
    assert search(person(), "pineapple").json()["results"] == []
    assert search(ben, "pineapple").json()["results"] == []  # not even for their author


def test_search_needs_two_characters_and_pages(person, monkeypatch):
    assert search(person(), " a ").status_code == 422
    monkeypatch.setattr(forum, "RESULTS_PER_PAGE", 2)
    anna = person("anna@example.com", "Anna")
    for i in range(3):
        start_topic(anna, title=f"Topic {i} about kale", body="kale")
    first = search(person(), "kale").json()
    assert len(first["results"]) == 2 and first["more"] is True
    second = search(person(), "kale", page=2).json()
    assert len(second["results"]) == 1 and second["more"] is False


def test_search_copes_with_odd_input(person):
    for q in ['"unfinished', "or or", "-", "<script>", "the"]:
        assert search(person(), q).status_code in (200, 422)


def test_ip_addresses_on_reports_go_after_30_days(sent, person, engine):
    """The privacy policy says so ("How long it is kept")."""
    from sqlalchemy import text
    t = start_topic(person("anna@example.com", "Anna")).json()["topic"]
    stranger = person()
    for ip in ("203.0.113.7", "203.0.113.8"):
        r = stranger.post(f"/api/posts/{t['first_post_id']}/reports", json={"reason": "Looks like spam"},
                          headers=dict(FROM_SITE, **{"X-Client-IP": ip}))
        assert r.status_code == 201, r.text
    with engine.begin() as conn:
        conn.execute(text("update reports set created_at = now() - interval '31 days' where ip = '203.0.113.7'"))
    stranger.post(f"/api/posts/{t['first_post_id']}/reports", json={"reason": "Still spam"},
                  headers=dict(FROM_SITE, **{"X-Client-IP": "203.0.113.9"}))
    with engine.connect() as conn:
        ips = sorted(str(ip) for (ip,) in conn.execute(text("select ip from reports where ip is not null")))
        assert conn.execute(text("select count(*) from reports")).scalar() == 3  # the reports themselves stay
    assert ips == ["203.0.113.8", "203.0.113.9"]
