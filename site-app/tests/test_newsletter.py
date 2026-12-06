"""The newsletter: the pop-up's sign-up, signing up with an account, the manage and unsubscribe links, the emails to
the subscriber and to Richard, and the admin's Newsletter section."""
import pytest
from sqlalchemy import text

from tests.conftest import FROM_SITE, ORIGIN
from tests.helpers import ADMIN_EMAIL


def rows(engine, statement="select * from newsletter_subscribers order by id"):
    with engine.connect() as conn:
        return conn.execute(text(statement)).mappings().all()


def join(c, email="zoe@example.com", frequency="weekly", ip="203.0.113.5", **more):
    body = {"email": email, "frequency": frequency, "page": f"{ORIGIN}/oura-ring?utm_source=x"}
    body.update(more)
    return c.post("/api/newsletter", json=body, headers=dict(FROM_SITE, **{"X-Client-IP": ip}))


@pytest.fixture
def alerts_on(sent, monkeypatch):
    monkeypatch.setenv("ALERT_EMAIL", ADMIN_EMAIL)


def test_the_popup_signs_someone_up_and_emails_both_of_them(client, engine, sent, alerts_on):
    r = join(client, " Zoe@Example.com ")
    assert r.status_code == 200 and r.json()["ok"]
    (sub,) = rows(engine)
    assert (sub["email"], sub["frequency"], sub["source"], sub["page"]) == ("zoe@example.com", "weekly", "popup", "/oura-ring")
    assert str(sub["ip"]) == "203.0.113.5" and sub["unsubscribed_at"] is None
    welcome = next(e for e in sent if e["to"] == "zoe@example.com")
    assert welcome["tag"] == "newsletter-welcome" and "about once a week" in welcome["text"]
    assert f"/api/newsletter/manage?token={sub['unsubscribe_token']}" in welcome["text"]
    assert welcome["headers"]["List-Unsubscribe"] == f"<{ORIGIN}/api/newsletter/unsubscribe?token={sub['unsubscribe_token']}>"
    alert = next(e for e in sent if e["to"] == ADMIN_EMAIL)
    assert alert["subject"] == "New newsletter subscriber: zoe@example.com (Weekly)"
    assert "from the pop-up on /oura-ring" in alert["text"] and "1 person is on the list" in alert["text"]
    assert f"{ORIGIN}/admin/newsletter?subscriber={sub['id']}" in alert["text"]


def test_signing_up_again_changes_how_often_without_more_emails(client, engine, sent):
    join(client)
    sent.clear()
    r = join(client, frequency="occasional")
    assert "already on the list" in r.json()["message"]
    assert rows(engine)[0]["frequency"] == "occasional" and sent == []


def test_bad_sign_ups_are_refused(client, engine):
    assert join(client, "not an address").status_code == 422
    assert join(client, frequency="daily").status_code == 422
    assert client.post("/api/newsletter", json={"email": "a@example.com"}).status_code == 403  # not from the site
    assert join(client, website="http://spam.example").status_code == 200  # a bot is told nothing...
    assert rows(engine) == []  # ...and nothing is kept


def test_one_connection_can_only_sign_up_so_many(client):
    for i in range(5):
        assert join(client, f"p{i}@example.com").status_code == 200
    assert join(client, "p5@example.com").status_code == 429
    assert join(client, "p5@example.com", ip="198.51.100.1").status_code == 200


def test_the_manage_link_changes_how_often_and_unsubscribes(client, engine, sent, alerts_on):
    join(client)
    token = rows(engine)[0]["unsubscribe_token"]
    page = client.get(f"/api/newsletter/manage?token={token}")
    assert page.status_code == 200 and "How often" in page.text and 'value="weekly" checked' in page.text
    assert rows(engine)[0]["unsubscribed_at"] is None  # opening it changes nothing
    client.post("/api/newsletter/manage", data={"token": token, "frequency": "monthly"})
    assert rows(engine)[0]["frequency"] == "monthly"
    sent.clear()
    r = client.post("/api/newsletter/unsubscribe", data={"token": token})
    assert "won’t get any more" in r.text and "Subscribe again" in r.text
    assert rows(engine)[0]["unsubscribed_at"] is not None
    assert [e["subject"] for e in sent] == ["Newsletter unsubscribe: zoe@example.com"]
    client.post("/api/newsletter/resubscribe", data={"token": token})
    assert rows(engine)[0]["unsubscribed_at"] is None
    assert client.get("/api/newsletter/manage?token=" + "0" * 64).status_code == 404


def test_email_apps_one_click_unsubscribe(client, engine):
    join(client)
    token = rows(engine)[0]["unsubscribe_token"]
    # posted from the email provider's own servers: no Origin, token in the address
    assert client.post(f"/api/newsletter/unsubscribe?token={token}").status_code == 200
    assert rows(engine)[0]["unsubscribed_at"] is not None
    opened = client.get(f"/api/newsletter/unsubscribe?token={token}", follow_redirects=False)
    assert opened.status_code == 303 and opened.headers["location"].startswith("/api/newsletter/manage?token=")


def test_signing_up_for_an_account_can_join_the_newsletter(person, engine, sent, alerts_on):
    anna = person("anna@example.com")
    r = anna.patch("/api/me", json={"display_name": "Anna", "newsletter": True, "newsletter_frequency": "monthly",
                                    "newsletter_source": "sign-up"}, headers=FROM_SITE)
    assert r.json()["newsletter"] is True and r.json()["newsletter_frequency"] == "monthly"
    (sub,) = rows(engine)
    assert (sub["email"], sub["source"]) == ("anna@example.com", "sign-up") and sub["user_id"]
    assert any("from signing up for an account" in e["text"] for e in sent if e["to"] == ADMIN_EMAIL)
    anna.patch("/api/me", json={"newsletter_frequency": "weekly"}, headers=FROM_SITE)
    assert rows(engine)[0]["frequency"] == "weekly"
    assert anna.patch("/api/me", json={"newsletter": False}, headers=FROM_SITE).json()["newsletter"] is False
    assert rows(engine)[0]["unsubscribed_at"] is not None


def test_an_account_finds_its_popup_sign_up_and_deleting_it_deletes_that(client, person, engine):
    join(client, "ben@example.com")
    ben = person("ben@example.com", "Ben")
    assert ben.get("/api/me").json()["newsletter"] is True
    ben.request("DELETE", "/api/me", json={"confirm": True}, headers=FROM_SITE)
    assert rows(engine) == []


def test_the_admin_section(admin, client, engine, sent):
    join(client, "zoe@example.com", "weekly")
    join(client, "yan@example.com", "monthly")
    data = admin.get("/api/admin/newsletter").json()
    assert data["stats"]["subscribed"] == 2 and data["stats"]["frequencies"] == {"weekly": 1, "monthly": 1, "occasional": 0}
    assert [s["email"] for s in data["subscribers"]] == ["yan@example.com", "zoe@example.com"]
    assert data["stats"]["pages"] == [{"name": "/oura-ring", "count": 2}]
    assert admin.get("/api/admin/me").json()["counts"]["subscribers"] == 2
    zoe = data["subscribers"][1]["id"]
    assert admin.post(f"/api/admin/newsletter/{zoe}/unsubscribe", json={}, headers=FROM_SITE).status_code == 200
    assert [s["email"] for s in admin.get("/api/admin/newsletter?show=unsubscribed").json()["subscribers"]] == ["zoe@example.com"]
    assert admin.get("/api/admin/newsletter?q=yan").json()["subscribers"][0]["email"] == "yan@example.com"
    csv = admin.get("/api/admin/newsletter.csv")
    assert csv.headers["content-type"].startswith("text/csv")
    assert "yan@example.com,monthly" in csv.text and "zoe@example.com" not in csv.text
    r = admin.post("/api/admin/newsletter", json={"email": "xia@example.com", "frequency": "occasional"}, headers=FROM_SITE)
    assert r.status_code == 200 and any(e["to"] == "xia@example.com" for e in sent)
    assert admin.delete(f"/api/admin/newsletter/{zoe}", headers=FROM_SITE).status_code == 200
    assert {r["email"] for r in rows(engine)} == {"yan@example.com", "xia@example.com"}
    actions = [e["action"] for e in admin.get("/api/admin/log").json()["entries"]]
    assert actions[:3] == ["subscriber.delete", "subscriber.add", "subscriber.unsubscribe"]


def test_only_the_admin_sees_the_list(client, person):
    join(client)
    for c in (client, person("anna@example.com", "Anna")):
        assert c.get("/api/admin/newsletter").status_code == 401
        assert c.get("/api/admin/newsletter.csv").status_code == 401
