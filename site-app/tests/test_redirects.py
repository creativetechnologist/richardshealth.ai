"""Redirects and short links (app/redirects.py, 19 Dec 2026)."""
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import text

from tests.conftest import FROM_SITE, ORIGIN
from tests.helpers import sign_in


def add(c, **body):
    return c.post("/api/admin/redirects", json=body, headers=FROM_SITE)


def follow(c, path, ua="Mozilla/5.0 (Macintosh) Safari/605", method="GET"):
    return c.request(method, f"/api/redirect{path}", headers={"User-Agent": ua}, follow_redirects=False)


def short(c, name="hba1c", to="/hba1c-blood-sugar-diabetes-medicines", **tags):
    tags = tags or {"utm_source": "x", "utm_medium": "social", "utm_campaign": "story-so-far",
                    "utm_content": "2026-12-21-54kg"}
    return add(c, from_path=f"/go/{name}", to_url=to, **tags)


def test_a_short_link_lands_on_its_page_with_the_posts_tags(admin, client):
    r = short(admin)
    assert r.status_code == 200, r.text
    link = r.json()["redirect"]
    assert link["kind"] == "short" and link["permanent"] is False and link["address"] == f"{ORIGIN}/go/hba1c"
    r = follow(client, "/go/hba1c")
    assert r.status_code == 302 and r.headers["cache-control"] == "no-store"
    where = urlsplit(r.headers["location"])
    assert f"{where.scheme}://{where.netloc}{where.path}" == f"{ORIGIN}/hba1c-blood-sugar-diabetes-medicines"
    assert parse_qs(where.query) == {"utm_source": ["x"], "utm_medium": ["social"], "utm_campaign": ["story-so-far"],
                                     "utm_content": ["2026-12-21-54kg"]}


def test_short_links_ignore_case_and_a_slash_on_the_end(admin, client):
    short(admin)
    assert follow(client, "/GO/HbA1c/").status_code == 302


def test_the_links_own_tags_win_and_the_visitors_query_is_kept(admin, client):
    short(admin, to="/press?utm_source=old&ref=kit#photos")
    r = follow(client, "/go/hba1c?utm_source=sneaky&page=2")
    where = urlsplit(r.headers["location"])
    q = parse_qs(where.query)
    assert q["utm_source"] == ["x"] and q["ref"] == ["kit"] and q["page"] == ["2"] and where.fragment == "photos"


def test_an_old_address_is_permanent_to_start_with_and_can_go_to_another_site(admin, client):
    r = add(admin, from_path="https://richardshealth.ai/blood-results.html", to_url="https://richardshealth.ai/blood-test-results")
    assert r.status_code == 200, r.text
    assert r.json()["redirect"]["from_path"] == "/blood-results"
    assert r.json()["redirect"]["to_url"] == "/blood-test-results"  # its own site is kept as a path
    r = follow(client, "/blood-results")
    assert r.status_code == 301 and r.headers["location"] == f"{ORIGIN}/blood-test-results"
    assert r.headers["cache-control"] == "no-cache"
    assert add(admin, from_path="/formulate", to_url="https://formulatedigital.co.uk/", permanent=False).status_code == 200
    r = follow(client, "/formulate?utm_source=linkedin")
    assert r.status_code == 302 and r.headers["location"] == "https://formulatedigital.co.uk/?utm_source=linkedin"


def test_an_address_with_no_redirect_is_404_for_caddy_to_show_its_page(client):
    assert follow(client, "/nothing-here").status_code == 404


def test_uses_are_counted_with_bots_apart_and_head_requests_not_at_all(admin, client):
    short(admin)
    follow(client, "/go/hba1c")
    follow(client, "/go/hba1c")
    follow(client, "/go/hba1c", ua="LinkedInBot/1.0 (compatible; Mozilla/5.0)")
    follow(client, "/go/hba1c", method="HEAD")
    [link] = admin.get("/api/admin/redirects").json()["short_links"]
    assert (link["uses"], link["uses_week"], link["bot_uses"]) == (2, 2, 1)
    assert link["last_used_at"]


def test_reserved_addresses_and_bad_ones_are_refused(admin):
    for path in ("/", "/api/health", "/admin", "/admin/users", "/comments/general", "/go", "/go/Two Words",
                 "/go/a/b", "/old?x=1", "https://elsewhere.example/old"):
        r = add(admin, from_path=path, to_url="/press")
        assert r.status_code == 422, path
    for to in ("press", "/api/health", "ftp://example.com/x", "javascript:alert(1)", "/two words"):
        assert add(admin, from_path="/old", to_url=to).status_code == 422, to


def test_tags_must_be_complete_and_on_the_list(admin):
    assert short(admin, utm_source="x").status_code == 422  # no medium or campaign
    assert short(admin, utm_source="myspace", utm_medium="social", utm_campaign="christmas").status_code == 422
    assert short(admin, utm_source="x", utm_medium="telepathy", utm_campaign="christmas").status_code == 422
    assert short(admin, utm_source="x", utm_medium="social", utm_campaign="Christmas Day").status_code == 422
    assert short(admin, utm_source="X", utm_medium="social", utm_campaign="christmas").status_code == 200  # lower cased


def test_loops_are_refused_even_through_other_redirects(admin):
    assert add(admin, from_path="/a", to_url="/a").status_code == 422
    assert add(admin, from_path="/a", to_url="/b").status_code == 200
    assert add(admin, from_path="/b", to_url="/c").status_code == 200
    r = add(admin, from_path="/c", to_url="/a?x=1")
    assert r.status_code == 422 and "loop" in r.json()["error"]
    assert add(admin, from_path="/c", to_url="/press").status_code == 200


def test_one_redirect_per_address(admin):
    assert add(admin, from_path="/old", to_url="/press").status_code == 200
    r = add(admin, from_path="/old/", to_url="/contact")
    assert r.status_code == 422 and "already" in r.json()["error"]


def test_editing_and_deleting_are_logged_and_in_the_audit_trail(admin, client, engine):
    rid = short(admin).json()["redirect"]["id"]
    r = admin.patch(f"/api/admin/redirects/{rid}", json={"from_path": "/go/hba1c", "to_url": "/blood-test-results",
                                                          "note": "X post, 21 Dec", "reason": "wrong page"},
                    headers=FROM_SITE)
    assert r.status_code == 200, r.text
    assert r.json()["redirect"]["utm_source"] is None and r.json()["redirect"]["note"] == "X post, 21 Dec"
    assert follow(client, "/go/hba1c").headers["location"] == f"{ORIGIN}/blood-test-results"
    assert admin.request("DELETE", f"/api/admin/redirects/{rid}", json={"reason": "done"}, headers=FROM_SITE).status_code == 200
    assert follow(client, "/go/hba1c").status_code == 404
    log = admin.get("/api/admin/log").json()["entries"]
    assert [e["action"] for e in log][:3] == ["redirect.delete", "redirect.edit", "redirect.add"]
    with engine.connect() as conn:
        ops = conn.execute(text("select action from audit_log where table_name = 'redirects' order by id")).scalars().all()
    assert ops == ["INSERT", "UPDATE", "DELETE"]


def test_editing_cant_make_a_loop_or_take_another_ones_address(admin):
    add(admin, from_path="/a", to_url="/b")
    b = add(admin, from_path="/b", to_url="/press").json()["redirect"]["id"]
    body = {"from_path": "/b", "to_url": "/a"}  # /a goes to /b
    assert admin.patch(f"/api/admin/redirects/{b}", json=body, headers=FROM_SITE).status_code == 422
    body = {"from_path": "/a", "to_url": "/press"}
    assert admin.patch(f"/api/admin/redirects/{b}", json=body, headers=FROM_SITE).status_code == 422
    body = {"from_path": "/b", "to_url": "/contact"}
    assert admin.patch(f"/api/admin/redirects/{b}", json=body, headers=FROM_SITE).status_code == 200


def test_only_the_admin_can_see_or_change_them(person, sent, admin):
    anna = person()
    sign_in(anna, sent, "anna@example.com")
    assert anna.get("/api/admin/redirects").status_code == 401
    assert add(anna, from_path="/old", to_url="/press").status_code == 401
    r = admin.post("/api/admin/redirects", json={"from_path": "/old", "to_url": "/press"})  # not from the site's pages
    assert r.status_code == 403


def test_the_list_gives_the_tag_choices(admin):
    data = admin.get("/api/admin/redirects").json()
    assert "x" in data["options"]["sources"] and "social" in data["options"]["mediums"]
    assert data["short_base"] == f"{ORIGIN}/go/"
