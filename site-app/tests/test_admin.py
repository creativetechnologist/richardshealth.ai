"""The site admin's data: who can reach it, moderating comments, banning people, and the admin log.

"forbiddenword" and "banned phrase" stand in for the publishing exclusion list (see conftest.py).
"""
import pytest
from sqlalchemy import text

from tests.conftest import FROM_SITE
from tests.forum_helpers import quick_posting, read_topic, reply, sql, start_topic  # noqa: F401
from tests.helpers import ADMIN_EMAIL, google_sign_in, sign_in

READS = ["/api/admin/me", "/api/admin/posts", "/api/admin/posts?show=reported", "/api/admin/users",
         "/api/admin/log", "/api/admin/redirects"]


def rows(engine, statement, **params):
    with engine.connect() as conn:
        return conn.execute(text(statement), params).all()


def act(c, path, method="POST", **body):
    return c.request(method, f"/api/admin{path}", json=body or None, headers=FROM_SITE)


def log_actions(c):
    return [e["action"] for e in c.get("/api/admin/log").json()["entries"]]


@pytest.fixture
def anna(person):
    return person("anna@example.com", "Anna")


@pytest.fixture
def ben(person):
    return person("ben@example.com", "Ben")


# ---- who can reach it ----------------------------------------------------------------------------------------------

def test_nobody_else_gets_anything(person, google, sent, anna):
    start_topic(anna, body="Something forbiddenword")  # a held post that must not leak
    by_email = person()
    sign_in(by_email, sent, ADMIN_EMAIL)  # the admin's address, but an email link
    for c in (person(), anna, by_email):
        for path in READS:
            r = c.get(path)
            assert r.status_code == 401, path
            assert r.json() == {"error": "Please sign in with Google to use the admin."}
        assert act(c, "/posts/1/hide").status_code == 401
        assert act(c, "/users/1/ban").status_code == 401


def test_the_admin_gets_it_and_it_isnt_cached(admin):
    for path in READS:
        r = admin.get(path)
        assert r.status_code == 200, path
        assert r.headers["Cache-Control"] == "no-store"
    me = admin.get("/api/admin/me").json()
    assert me["email"] == ADMIN_EMAIL and me["display_name"] == "Richard" and me["expires_at"]


def test_changes_must_come_from_the_sites_pages(admin, anna):
    t = start_topic(anna).json()["topic"]
    for headers in ({}, {"X-Requested-With": "richardshealth"},
                    {"X-Requested-With": "richardshealth", "Origin": "https://elsewhere.example"}):
        r = admin.post(f"/api/admin/topics/{t['id']}/lock", headers=headers)
        assert r.status_code == 403
    assert act(admin, f"/topics/{t['id']}/lock").status_code == 200


def test_the_admin_can_use_a_reserved_name(admin):
    assert admin.get("/api/me").json()["display_name"] == "Richard"


# ---- held posts ----------------------------------------------------------------------------------------------------

def test_held_posts_wait_in_a_queue_with_their_words(admin, anna, ben):
    t = start_topic(anna).json()["topic"]
    held = reply(ben, t["id"], "I wonder about forbiddenword").json()["post"]
    reply(ben, t["id"], "Nothing to see here")
    queue = admin.get("/api/admin/posts?show=held").json()
    assert queue["counts"]["held"] == 1
    [p] = queue["posts"]
    assert p["id"] == held["id"] and p["held"] and p["matches_list"] is True
    assert p["body"] == "I wonder about forbiddenword" and p["author"]["display_name"] == "Ben"
    assert p["topic"]["title"] == "Love the charts" and p["board"]["slug"] == "site"


def test_a_topic_held_for_its_title_is_in_the_queue(admin, anna):
    t = start_topic(anna, title="About forbiddenword", body="Fine words").json()
    [p] = admin.get("/api/admin/posts?show=held").json()["posts"]
    assert p["first"] and p["status"] == "live" and p["held"] and p["matches_list"] is True
    assert p["topic"]["status"] == "held" and p["id"] == t["topic"]["first_post_id"]


def test_approving_words_that_still_match_needs_confirming(admin, anna, ben):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "I wonder about forbiddenword").json()["post"]
    r = act(admin, f"/posts/{p['id']}/approve")
    assert r.status_code == 409 and "still match" in r.json()["error"]
    assert [x["id"] for x in read_topic(anna, t["url"]).json()["posts"]] == [t["first_post_id"]]  # still held
    r = act(admin, f"/posts/{p['id']}/approve", confirm=True, reason="A word used another way")
    assert r.status_code == 200 and r.json()["post"]["status"] == "live"
    assert p["id"] in [x["id"] for x in read_topic(anna, t["url"]).json()["posts"]]
    [entry] = admin.get("/api/admin/log").json()["entries"]
    assert entry["action"] == "post.approve" and entry["reason"] == "A word used another way"
    assert entry["details"]["matched_list"] is True and entry["target_id"] == p["id"]


def test_editing_a_held_post_then_approving_it(admin, anna, ben):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "I wonder about forbiddenword").json()["post"]
    r = act(admin, f"/posts/{p['id']}", "PATCH", body="I wonder about that")
    assert r.status_code == 200 and r.json()["post"]["status"] == "held"  # an edit alone never publishes it
    assert "still waiting for approval" in r.json()["message"]
    assert p["id"] not in [x["id"] for x in read_topic(anna, t["url"]).json()["posts"]]
    r = act(admin, f"/posts/{p['id']}/approve")  # no longer matches, so no confirming needed
    assert r.status_code == 200 and r.json()["post"]["status"] == "live"
    assert [x["body"] for x in read_topic(anna, t["url"]).json()["posts"]][-1] == "I wonder about that"
    assert log_actions(admin) == ["post.approve", "post.edit"]


def test_approving_a_held_topic(admin, anna, ben):
    t = start_topic(anna, title="About forbiddenword", body="Fine words").json()["topic"]
    first = t["first_post_id"]
    assert act(admin, f"/topics/{t['id']}", "PATCH", title="About the charts").json()["topic"]["status"] == "held"
    assert act(admin, f"/posts/{first}/approve").status_code == 200
    r = read_topic(ben, t["url"])
    assert r.status_code == 200 and r.json()["topic"]["title"] == "About the charts"


def test_rejecting_a_held_post(admin, anna, ben):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "I wonder about forbiddenword").json()["post"]
    assert act(admin, f"/posts/{p['id']}/reject").json()["post"]["status"] == "hidden"
    assert p["id"] not in [x["id"] for x in read_topic(ben, t["url"]).json()["posts"]]  # not even its author
    assert admin.get("/api/admin/posts?show=held").json()["posts"] == []
    assert act(admin, f"/posts/{p['id']}/approve").status_code == 409


def test_only_held_posts_can_be_approved_or_rejected(admin, anna):
    t = start_topic(anna).json()["topic"]
    for action in ("approve", "reject"):
        assert act(admin, f"/posts/{t['first_post_id']}/{action}").status_code == 409


# ---- hiding, restoring, editing and deleting -----------------------------------------------------------------------

def test_hiding_and_restoring_a_post(admin, anna, ben):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "Rude words").json()["post"]
    r = act(admin, f"/posts/{p['id']}/hide", reason="Rude")
    assert r.status_code == 200 and r.json()["post"]["status"] == "hidden"
    assert p["id"] not in [x["id"] for x in read_topic(anna, t["url"]).json()["posts"]]
    assert [x["id"] for x in admin.get("/api/admin/posts?show=hidden").json()["posts"]] == [p["id"]]
    assert act(admin, f"/posts/{p['id']}/restore").json()["post"]["status"] == "live"
    assert p["id"] in [x["id"] for x in read_topic(anna, t["url"]).json()["posts"]]
    assert act(admin, f"/posts/{p['id']}/restore").status_code == 409
    assert log_actions(admin) == ["post.restore", "post.hide"]


def test_restoring_never_publishes_a_match(admin, anna, ben, engine):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "Fine for now").json()["post"]
    act(admin, f"/posts/{p['id']}/hide")
    sql(engine, "update posts set body = 'Now with forbiddenword' where id = :id", id=p["id"])
    r = act(admin, f"/posts/{p['id']}/restore")
    assert r.json()["post"]["status"] == "held" and "waiting for approval" in r.json()["message"]


def test_hiding_an_opening_post_hides_its_topic(admin, anna, ben):
    t = start_topic(anna).json()["topic"]
    reply(ben, t["id"])
    act(admin, f"/posts/{t['first_post_id']}/hide")
    assert read_topic(ben, t["url"]).status_code == 404
    assert act(admin, f"/posts/{t['first_post_id']}/restore").json()["post"]["topic"]["status"] == "live"
    assert read_topic(ben, t["url"]).status_code == 200


def test_editing_a_live_post_checks_the_new_words(admin, anna, ben):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "My number is 07700 900123").json()["post"]
    r = act(admin, f"/posts/{p['id']}", "PATCH", body="My number is (removed)", reason="Phone number")
    assert r.json()["post"]["status"] == "live" and r.json()["post"]["edited_at"]
    assert read_topic(anna, t["url"]).json()["posts"][-1]["body"] == "My number is (removed)"
    r = act(admin, f"/posts/{p['id']}", "PATCH", body="Now about forbiddenword")
    assert r.json()["post"]["status"] == "held"


def test_deleting_a_reply_and_a_topic(admin, anna, ben, engine):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"]).json()["post"]
    r = act(admin, f"/posts/{t['first_post_id']}", "DELETE")
    assert r.status_code == 409 and "Delete the whole topic" in r.json()["error"]
    assert act(admin, f"/posts/{p['id']}", "DELETE").status_code == 200
    assert rows(engine, "select count(*) from posts where id = :id", id=p["id"]) == [(0,)]
    r = act(admin, f"/topics/{t['id']}", "DELETE", reason="Spam")
    assert r.status_code == 200 and "1 post" in r.json()["message"]
    assert read_topic(anna, t["url"]).status_code == 404
    assert log_actions(admin) == ["topic.delete", "post.delete"]
    assert admin.get("/api/admin/posts?post=%d" % p["id"]).status_code == 404


# ---- topics --------------------------------------------------------------------------------------------------------

def test_pinning_and_locking(admin, anna, ben):
    old = start_topic(anna, title="An older topic").json()["topic"]
    start_topic(anna, title="A newer topic")
    assert act(admin, f"/topics/{old['id']}/pin").json()["topic"]["pinned"] is True
    assert [t["title"] for t in ben.get("/api/boards/site").json()["topics"]][0] == "An older topic"
    act(admin, f"/topics/{old['id']}/lock")
    assert reply(ben, old["id"]).status_code == 403
    act(admin, f"/topics/{old['id']}/unlock")
    assert reply(ben, old["id"]).status_code == 201
    assert act(admin, f"/topics/{old['id']}/explode").status_code == 404
    assert log_actions(admin) == ["topic.unlock", "topic.lock", "topic.pin"]


def test_hiding_and_restoring_a_topic(admin, anna, ben):
    t = start_topic(anna).json()["topic"]
    act(admin, f"/topics/{t['id']}/hide")
    assert read_topic(ben, t["url"]).status_code == 404
    assert act(admin, f"/topics/{t['id']}/restore").json()["topic"]["status"] == "live"
    assert read_topic(ben, t["url"]).status_code == 200


# ---- reports -------------------------------------------------------------------------------------------------------

def test_reports_and_dismissing_them(admin, anna, ben, person):
    t = start_topic(anna).json()["topic"]
    ben.post(f"/api/posts/{t['first_post_id']}/reports", json={"reason": "Looks like spam"}, headers=FROM_SITE)
    person().post(f"/api/posts/{t['first_post_id']}/reports", json={"reason": "Spam"}, headers=FROM_SITE)
    listed = admin.get("/api/admin/posts?show=reported").json()
    assert listed["counts"]["reported"] == 1
    [p] = listed["posts"]
    assert [(r["reason"], r["reporter"]) for r in p["reports"]] == [("Looks like spam", "Ben"), ("Spam", None)]
    assert act(admin, f"/posts/{p['id']}/dismiss-reports").status_code == 200
    assert admin.get("/api/admin/posts?show=reported").json()["posts"] == []
    assert act(admin, f"/posts/{p['id']}/dismiss-reports").status_code == 409
    assert read_topic(anna, t["url"]).status_code == 200  # the post stays up


def test_hiding_a_reported_post_deals_with_its_reports(admin, anna, ben, engine):
    t = start_topic(anna).json()["topic"]
    p = reply(anna, t["id"], "Rude").json()["post"]
    ben.post(f"/api/posts/{p['id']}/reports", json={"reason": "Rude"}, headers=FROM_SITE)
    act(admin, f"/posts/{p['id']}/hide")
    assert rows(engine, "select outcome, resolved_by is not null from reports") == [("hidden", True)]


# ---- lists ---------------------------------------------------------------------------------------------------------

def test_recent_posts_one_post_and_one_persons_posts(admin, anna, ben):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"]).json()["post"]
    assert [x["id"] for x in admin.get("/api/admin/posts?show=recent").json()["posts"]] == [p["id"], t["first_post_id"]]
    assert [x["id"] for x in admin.get(f"/api/admin/posts?post={p['id']}").json()["posts"]] == [p["id"]]
    ben_id = admin.get("/api/admin/users?q=ben").json()["users"][0]["id"]
    assert [x["id"] for x in admin.get(f"/api/admin/posts?author={ben_id}").json()["posts"]] == [p["id"]]
    assert admin.get("/api/admin/posts?show=everything").status_code == 422


# ---- users ---------------------------------------------------------------------------------------------------------

def test_users_and_searching_them(admin, anna, ben):
    users = admin.get("/api/admin/users").json()["users"]
    assert [u["display_name"] for u in users] == ["Ben", "Anna", "Richard"]
    richard = users[-1]
    assert richard["is_admin"] and richard["providers"] == ["google"] and richard["email"] == ADMIN_EMAIL
    assert [u["email"] for u in admin.get("/api/admin/users?q=ANNA@").json()["users"]] == ["anna@example.com"]
    assert admin.get("/api/admin/users?q=%25").json()["users"] == []  # % is just a character


def test_banning_and_unbanning(admin, anna, ben, sent):
    t = start_topic(anna).json()["topic"]
    reply(ben, t["id"], "One")
    reply(ben, t["id"], "Two")
    ben_id = admin.get("/api/admin/users?q=ben").json()["users"][0]["id"]
    r = act(admin, f"/users/{ben_id}/ban", reason="Spamming", hide_posts=True)
    assert r.status_code == 200 and "2 of their posts are hidden" in r.json()["message"]
    assert r.json()["user"]["banned_at"] and r.json()["user"]["ban_reason"] == "Spamming"
    assert ben.get("/api/me").json() == {"signed_in": False}  # signed out everywhere
    assert [x["body"] for x in read_topic(anna, t["url"]).json()["posts"]] == ["The weight chart is brilliant."]
    again = ben.post("/api/auth/email-link", json={"email": "ben@example.com"}, headers=FROM_SITE)
    assert again.status_code == 202
    from tests.helpers import press_sign_in, token_in
    assert press_sign_in(ben, token_in(sent[-1])).status_code == 403
    assert act(admin, f"/users/{ben_id}/ban").status_code == 409
    assert act(admin, f"/users/{ben_id}/unban").status_code == 200
    assert act(admin, f"/users/{ben_id}/unban").status_code == 409
    assert admin.get("/api/admin/users?show=banned").json()["users"] == []
    assert log_actions(admin) == ["user.unban", "user.ban"]
    [_, ban] = admin.get("/api/admin/log").json()["entries"]
    assert ban["details"] == {"posts_hidden": 2} and ban["reason"] == "Spamming"


def test_the_admin_cant_be_banned(admin):
    richard = admin.get("/api/admin/users").json()["users"][0]
    assert act(admin, f"/users/{richard['id']}/ban").status_code == 409


def test_unknown_things(admin):
    assert act(admin, "/posts/999999/hide").status_code == 404
    assert act(admin, "/topics/999999/lock").status_code == 404
    assert act(admin, "/users/999999/ban").status_code == 404
    assert admin.get("/api/admin/posts?post=999999").status_code == 404


def test_reasons_are_kept_short(admin, anna):
    t = start_topic(anna).json()["topic"]
    assert act(admin, f"/topics/{t['id']}/lock", reason="x" * 501).status_code == 422


def test_the_guard_must_be_set_to_approve_or_restore(admin, anna, ben, monkeypatch):
    t = start_topic(anna).json()["topic"]
    p = reply(ben, t["id"], "I wonder about forbiddenword").json()["post"]
    monkeypatch.delenv("PUBLISH_EXCLUSIONS")
    assert act(admin, f"/posts/{p['id']}/approve", confirm=True).status_code == 503
    assert admin.get("/api/admin/posts?show=held").json()["posts"][0]["matches_list"] is None
