"""Signing in with an email link."""
import hashlib

from sqlalchemy import text

from app import mail
from tests.conftest import FROM_SITE, ORIGIN
from tests.helpers import ask_for_link, press_sign_in, sign_in, token_in


def rows(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).all()


def test_the_link_is_emailed_and_only_its_hash_is_kept(client, sent, engine):
    r = ask_for_link(client)
    assert r.status_code == 202
    assert "Check your email" in r.json()["message"]
    assert len(sent) == 1 and sent[0]["to"] == "anna@example.com" and sent[0]["tag"] == "sign-in"
    assert f"{ORIGIN}/api/auth/sign-in?token=" in sent[0]["text"] and "15 minutes" in sent[0]["text"]
    token = token_in(sent[0])
    [(stored,)] = rows(engine, "select token_hash from login_links")
    assert stored == hashlib.sha256(token.encode()).hexdigest() and token not in stored


def test_email_addresses_are_tidied(client, sent, engine):
    ask_for_link(client, "  Anna@Example.COM ")
    assert sent[0]["to"] == "anna@example.com"


def test_a_bad_email_address_is_refused(client, sent):
    for bad in ["", "anna", "anna@", "anna@example", "an na@example.com", "a" * 250 + "@example.com"]:
        r = ask_for_link(client, bad)
        assert r.status_code == 422 and r.json()["error"] == "Please enter a valid email address."
    assert sent == []


def test_asking_for_a_link_must_come_from_the_sites_pages(client, sent):
    body = {"email": "anna@example.com"}
    assert client.post("/api/auth/email-link", json=body, headers={"Origin": ORIGIN}).status_code == 403
    assert client.post("/api/auth/email-link", json=body,
                       headers={"Origin": "https://evil.example", "X-Requested-With": "richardshealth"}).status_code == 403
    assert sent == []


def test_too_many_links_for_one_address(client, sent):
    for _ in range(3):
        assert ask_for_link(client).status_code == 202
    r = ask_for_link(client)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    assert len(sent) == 3
    assert ask_for_link(client, "ben@example.com").status_code == 202  # someone else is unaffected


def test_too_many_links_from_one_connection(client, sent):
    for i in range(10):
        assert ask_for_link(client, f"person{i}@example.com", ip="203.0.113.7").status_code == 202
    assert ask_for_link(client, "person10@example.com", ip="203.0.113.7").status_code == 429
    assert ask_for_link(client, "person10@example.com", ip="203.0.113.8").status_code == 202


def test_opening_the_link_shows_a_button_and_doesnt_use_it_up(client, sent):
    ask_for_link(client)
    token = token_in(sent[0])
    for _ in range(2):  # an email system scanning the link, then the person
        r = client.get(f"/api/auth/sign-in?token={token}")
        assert r.status_code == 200 and '<button type="submit">Sign in</button>' in r.text
        assert r.headers["Cache-Control"] == "no-store" and 'name="robots" content="noindex"' in r.text
    assert press_sign_in(client, token).status_code == 303


def test_signing_in_makes_the_account_and_sets_a_safe_cookie(client, sent, engine):
    r = sign_in(client, sent)
    assert r.headers["Location"] == "/comments"
    cookie = r.headers["Set-Cookie"]
    assert cookie.startswith("hd_session=") and "HttpOnly" in cookie and "Secure" in cookie
    assert "SameSite=lax" in cookie and "Max-Age=2592000" in cookie and "Path=/" in cookie
    assert rows(engine, "select email from users") == [("anna@example.com",)]
    assert client.get("/api/me").json() == {"signed_in": True, "email": "anna@example.com", "display_name": None,
                                            "needs_display_name": True, "reply_emails": True,
                                            "newsletter": False, "newsletter_frequency": None, "admin": False}


def test_a_link_works_once(client, sent):
    sign_in(client, sent)
    token = token_in(sent[0])
    assert press_sign_in(client, token).status_code == 410
    assert client.get(f"/api/auth/sign-in?token={token}").status_code == 410


def test_an_expired_link_doesnt_work(client, sent, engine):
    ask_for_link(client)
    with engine.begin() as conn:
        conn.execute(text("update login_links set expires_at = now() - interval '1 minute'"))
    token = token_in(sent[0])
    r = client.get(f"/api/auth/sign-in?token={token}")
    assert r.status_code == 410 and "This link has expired" in r.text
    assert press_sign_in(client, token).status_code == 410


def test_rubbish_tokens_get_the_expired_page(client, sent):
    for token in ["", "short", "x" * 200, "<script>alert(1)</script>" + "a" * 30]:
        r = client.get("/api/auth/sign-in", params={"token": token})
        assert r.status_code == 410 and "<script>" not in r.text


def test_the_button_only_works_from_the_sites_own_page(client, sent):
    ask_for_link(client)
    token = token_in(sent[0])
    assert press_sign_in(client, token, origin="https://evil.example").status_code == 403
    assert press_sign_in(client, token).status_code == 303  # the link wasn't used up


def test_going_back_to_the_page_asked_for(client, sent):
    assert sign_in(client, sent, next="/comments/site/love-the-charts").headers["Location"] == "/comments/site/love-the-charts"
    for bad in ["//evil.example/x", "https://evil.example", "/\\evil.example", "comments"]:
        assert sign_in(client, sent, f"p{len(sent)}@example.com", next=bad).headers["Location"] == "/comments"


def test_signing_in_again_uses_the_same_account(client, sent, engine):
    sign_in(client, sent)
    sign_in(client, sent, "ANNA@example.com")
    assert rows(engine, "select count(*) from users") == [(1,)]
    assert rows(engine, "select count(*) from sessions") == [(2,)]


def test_a_suspended_account_cant_sign_in(client, sent, engine):
    sign_in(client, sent)
    client.cookies.clear()
    with engine.begin() as conn:
        conn.execute(text("update users set banned_at = now()"))
    ask_for_link(client)
    r = press_sign_in(client, token_in(sent[-1]))
    assert r.status_code == 403 and "suspended" in r.text and "set-cookie" not in r.headers


def test_signing_out(client, sent, engine):
    sign_in(client, sent)
    old = client.cookies.get("hd_session")
    assert client.post("/api/auth/sign-out", headers={"Origin": ORIGIN}).status_code == 403  # not from the site
    r = client.post("/api/auth/sign-out", headers=FROM_SITE)
    assert r.status_code == 200 and 'hd_session=""' in r.headers["Set-Cookie"]
    assert rows(engine, "select count(*) from sessions") == [(0,)]
    client.cookies.set("hd_session", old, domain="testserver")
    assert client.get("/api/me").json() == {"signed_in": False}


def test_an_expired_session_counts_as_signed_out(client, sent, engine):
    sign_in(client, sent)
    with engine.begin() as conn:
        conn.execute(text("update sessions set expires_at = now() - interval '1 second'"))
    assert client.get("/api/me").json() == {"signed_in": False}


def test_old_links_are_deleted_after_a_week(client, sent, engine):
    with engine.begin() as conn:
        conn.execute(text("insert into login_links (email, token_hash, ip, created_at, expires_at) values "
                          "('old@example.com', 'x', '203.0.113.1', now() - interval '8 days', now() - interval '8 days')"))
    ask_for_link(client)
    assert rows(engine, "select email from login_links") == [("anna@example.com",)]


def test_when_email_isnt_set_up(client, sent, engine, monkeypatch):
    def not_set_up(*a, **kw):
        raise mail.MailNotConfigured()
    monkeypatch.setattr(mail, "send", not_set_up)
    r = ask_for_link(client)
    assert r.status_code == 503 and "isn’t switched on yet" in r.json()["error"]
    assert rows(engine, "select count(*) from login_links") == [(0,)]


def test_when_sending_fails(client, sent, engine, monkeypatch):
    def fails(*a, **kw):
        raise OSError("Postmark is down")
    monkeypatch.setattr(mail, "send", fails)
    r = ask_for_link(client)
    assert r.status_code == 502 and "couldn’t send" in r.json()["error"]
    assert rows(engine, "select count(*) from login_links") == [(0,)]
