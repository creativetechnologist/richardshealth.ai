"""Visits: page views posted by visits.js, where each came from, and the admin's Visitors section."""
import pytest
from sqlalchemy import text

from app.visits import classify
from tests.conftest import FROM_SITE, ORIGIN

CHROME_MAC = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
SAFARI_IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
                 "Version/18.1 Mobile/15E148 Safari/604.1")


def view(c, path="/", referrer=None, session="tab-1", landing=True, ip="203.0.113.9", ua=CHROME_MAC, **more):
    body = {"url": f"{ORIGIN}{path}", "referrer": referrer, "title": "Richard’s Health", "session": session,
            "landing": landing, "navigation": "navigate", "screen": "1512x982", "viewport": "1400x860",
            "pixel_ratio": 2, "timezone": "Europe/London", "languages": "en-GB,en", "connection": "4g"}
    body.update(more)
    return c.post("/api/visits", json=body, headers=dict(FROM_SITE, **{"X-Client-IP": ip, "User-Agent": ua}))


def rows(engine):
    with engine.connect() as conn:
        return conn.execute(text("select * from visits order by id")).mappings().all()


@pytest.mark.parametrize("params, host, expected", [
    ({}, None, ("(direct)", "direct", None)),
    ({}, "google.co.uk", ("google", "organic", None)),
    ({}, "gemini.google.com", ("gemini", "ai", None)),
    ({}, "chatgpt.com", ("chatgpt", "ai", None)),
    ({}, "lnkd.in", ("linkedin", "social", None)),
    ({}, "t.co", ("x", "social", None)),
    ({}, "com.google.android.gm", ("gmail", "email", None)),
    ({}, "someblog.example", ("someblog.example", "referral", None)),
    ({"utm_source": "Newsletter", "utm_medium": "Email"}, "google.com", ("newsletter", "email", None)),
    ({"utm_source": "linkedin"}, None, ("linkedin", "campaign", None)),
    ({"ref": "producthunt"}, None, ("producthunt", "referral", None)),
    ({"gclid": "abc"}, "google.com", ("google", "cpc", "gclid")),
    ({"fbclid": "abc"}, None, ("facebook", "social", "fbclid")),
])
def test_where_a_visit_came_from(params, host, expected):
    assert classify(params, host) == expected


def test_a_page_view_is_recorded_with_everything(client, engine):
    r = view(client, "/oura-ring?utm_source=linkedin&utm_medium=social&utm_campaign=launch",
             referrer="https://www.linkedin.com/feed/")
    assert r.status_code == 204
    (v,) = rows(engine)
    assert v["path"] == "/oura-ring" and v["query"].startswith("utm_source=linkedin")
    assert (v["source"], v["medium"], v["utm_campaign"]) == ("linkedin", "social", "launch")
    assert v["referrer"] == "https://www.linkedin.com/feed/" and v["referrer_host"] == "linkedin.com"
    assert str(v["ip"]) == "203.0.113.9" and (v["browser"], v["os"], v["device"]) == ("Chrome", "Mac", "desktop")
    assert v["landing"] and not v["is_bot"] and v["screen"] == "1512x982" and v["timezone"] == "Europe/London"
    assert v["language"] == "en-GB,en" and v["pixel_ratio"] == 2 and v["user_id"] is None


def test_later_pages_in_a_tab_keep_the_source_it_arrived_from(client, engine):
    view(client, "/", referrer="https://www.google.com/")
    view(client, "/oura-ring", referrer=f"{ORIGIN}/", landing=False)
    view(client, "/oura-ring", referrer="https://www.google.com/", landing=False, navigation="reload")
    assert [(v["source"], v["landing"]) for v in rows(engine)] == [("google", True), ("google", False), ("google", False)]


def test_an_inside_page_without_a_tab_counts_as_internal(client, engine):
    view(client, "/contact", referrer=f"{ORIGIN}/", session=None, landing=False)
    assert rows(engine)[0]["source"] == "(internal)"


def test_bots_are_marked(client, engine):
    view(client, ua="Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)")
    view(client, ua=CHROME_MAC, webdriver=True)
    assert [(v["is_bot"], v["device"]) for v in rows(engine)] == [(True, "bot"), (True, "bot")]


def test_only_from_the_sites_pages(client, engine):
    r = client.post("/api/visits", json={"url": f"{ORIGIN}/"}, headers={"Origin": "https://elsewhere.example"})
    assert r.status_code == 403 and rows(engine) == []


def test_a_flood_from_one_address_stops_being_recorded(client, engine, monkeypatch):
    from app import visits
    monkeypatch.setattr(visits, "VIEWS_PER_CONNECTION", (600, 3))
    for _ in range(5):
        assert view(client).status_code == 204
    assert len(rows(engine)) == 3


def test_a_signed_in_visitor_is_linked_to_their_account(person, engine):
    anna = person("anna@example.com", "Anna")
    view(anna)
    assert rows(engine)[0]["user_id"] is not None


def test_the_admin_sees_the_top_sources(admin, client, engine):
    for i in range(3):
        view(client, "/", referrer="https://www.linkedin.com/", session=f"li-{i}", ip=f"203.0.113.{i}")
        view(client, "/oura-ring", referrer=f"{ORIGIN}/", session=f"li-{i}", landing=False, ip=f"203.0.113.{i}")
    view(client, "/", referrer="https://www.google.com/", session="g-1", ip="198.51.100.1", ua=SAFARI_IPHONE)
    view(client, "/", session="d-1", ip="198.51.100.2")
    view(client, "/", session="bot", ua="curl/8.0")
    data = admin.get("/api/admin/visits?hours=24&top=2").json()
    assert data["totals"] == {"visits": 5, "visitors": 5, "pages": 8, "bots": 1}
    assert [(s["source"], s["visits"], s["visitors"], s["pages"]) for s in data["sources"]] == [
        ("linkedin", 3, 3, 6), ("(direct)", 1, 1, 1)]  # google ties with direct: the latest goes first
    assert len(data["visits"]) == 8 and data["visits"][0]["ip"] == "198.51.100.2"
    assert {"name": "mobile", "count": 1} in data["devices"]
    only = admin.get("/api/admin/visits?source=google").json()
    assert [v["path"] for v in only["visits"]] == ["/"] and only["visits"][0]["browser"] == "Safari"
    assert len(admin.get("/api/admin/visits?bots=true").json()["visits"]) == 9
    assert admin.get("/api/admin/me").json()["counts"]["visits_today"] == 5
    assert admin.get("/api/admin/visits?hours=5").status_code == 422


def test_the_admin_sees_each_campaign_and_post(admin, client):
    tagged = "/?utm_source=x&utm_medium=social&utm_campaign=story-so-far&utm_content=2026-12-18-54kg"
    view(client, tagged, session="x-1", ip="203.0.113.1")
    view(client, "/blood-test-results", referrer=f"{ORIGIN}/", session="x-1", landing=False, ip="203.0.113.1")
    view(client, tagged.replace("utm_source=x", "utm_source=bluesky"), session="b-1", ip="203.0.113.2")
    view(client, "/press?utm_source=outreach&utm_medium=email&utm_campaign=press-2026-12&utm_content=bbc-news",
         session="p-1", ip="203.0.113.3")
    view(client, tagged, session="bot", ua="curl/8.0")
    view(client, "/", session="d-1", ip="203.0.113.4")
    data = admin.get("/api/admin/visits").json()
    got = {(c["campaign"], c["content"]): (c["visits"], c["visitors"], c["pages"], c["sources"], c["mediums"])
           for c in data["campaigns"]}
    assert got == {("story-so-far", "2026-12-18-54kg"): (2, 2, 3, "bluesky, x", "social"),
                   ("press-2026-12", "bbc-news"): (1, 1, 1, "outreach", "email")}


def test_only_the_admin_sees_visits(client):
    assert client.get("/api/admin/visits").status_code == 401
