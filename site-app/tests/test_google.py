"""Signing in with Google, and the admin session it gives the admin's account. Google itself is faked."""
import base64
import hashlib
import time
from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from sqlalchemy import text

from app import oauth
from tests.conftest import FROM_SITE
from tests.helpers import (ADMIN_EMAIL, GOOGLE_CLIENT_ID, good_claims, google_back, google_sign_in, sign_in,
                           start_google)


def rows(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).all()


def run(engine, sql, **params):
    with engine.begin() as conn:
        conn.execute(text(sql), params)


def test_start_sends_the_browser_to_google(person, google, engine):
    r, asked = start_google(person(), next="/comments/site")
    where = urlsplit(r.headers["Location"])
    assert f"{where.scheme}://{where.netloc}{where.path}" == "https://accounts.google.com/o/oauth2/v2/auth"
    assert asked["client_id"] == GOOGLE_CLIENT_ID
    assert asked["redirect_uri"] == "https://richardshealth.ai/api/auth/google/callback"
    assert asked["response_type"] == "code" and asked["scope"] == "openid email"
    assert asked["code_challenge_method"] == "S256" and asked["prompt"] == "select_account"
    assert len(asked["state"]) >= 40 and len(asked["nonce"]) >= 40 and asked["state"] != asked["nonce"]
    cookie = r.headers["Set-Cookie"]
    assert cookie.startswith("hd_oauth=") and "HttpOnly" in cookie and "Secure" in cookie
    assert "SameSite=lax" in cookie and "Path=/api/auth" in cookie and "Max-Age=600" in cookie
    assert r.headers["Cache-Control"] == "no-store"
    # only a hash of the state is kept
    [(state_hash, next_path)] = rows(engine, "select state_hash, next_path from sign_in_starts")
    assert state_hash == hashlib.sha256(asked["state"].encode()).hexdigest() and next_path == "/comments/site"


def test_signing_in_with_google_makes_the_account(person, google, engine):
    c = person()
    r = google_sign_in(c, google)
    assert r.status_code == 303 and r.headers["Location"] == "/comments"
    cookies = r.headers.get_list("Set-Cookie")
    session = next(x for x in cookies if x.startswith("hd_session="))
    assert "HttpOnly" in session and "Secure" in session and "Max-Age=2592000" in session  # 30 days
    cleared = next(x for x in cookies if x.startswith("hd_oauth="))  # the start cookie is cleared
    assert "Max-Age=0" in cleared and "Path=/api/auth" in cleared
    me = c.get("/api/me").json()
    assert me["signed_in"] and me["email"] == "anna@example.com" and me["admin"] is False
    assert rows(engine, "select provider, subject, email from identities") == [("google", "google-anna",
                                                                                "anna@example.com")]
    assert rows(engine, "select count(*) from sign_in_starts") == [(0,)]


def test_the_code_is_swapped_with_the_pkce_verifier(person, google):
    c = person()
    _, asked = start_google(c)
    google.claims = good_claims(asked)
    google_back(c, asked, code="the-code")
    [(url, fields)] = google.calls
    assert url == "https://oauth2.googleapis.com/token"
    assert fields["grant_type"] == "authorization_code" and fields["code"] == "the-code"
    assert fields["client_id"] == GOOGLE_CLIENT_ID and fields["client_secret"] == "test-secret"
    assert fields["redirect_uri"] == "https://richardshealth.ai/api/auth/google/callback"
    challenge = base64.urlsafe_b64encode(hashlib.sha256(fields["code_verifier"].encode()).digest()).rstrip(b"=")
    assert challenge.decode() == asked["code_challenge"]


@pytest.mark.parametrize("next, goes_to", [("/comments/site/hello", "/comments/site/hello"),
                                           ("//elsewhere.example", "/comments"),
                                           ("https://elsewhere.example/", "/comments")])
def test_back_to_the_page_you_were_on_but_only_on_this_site(person, google, next, goes_to):
    assert google_sign_in(person(), google, next=next).headers["Location"] == goes_to


def test_google_joins_the_account_with_the_same_email(person, google, sent, engine):
    first = person("anna@example.com", "Anna")  # signed up with an email link
    [(user_id,)] = rows(engine, "select id from users")
    c = person()
    google_sign_in(c, google, email="Anna@Example.com")
    assert c.get("/api/me").json()["display_name"] == "Anna"
    assert rows(engine, "select user_id from identities") == [(user_id,)]
    # later, the Google account's address changes: it is still the same person
    google_sign_in(person(), google, email="anna.new@example.com")
    assert rows(engine, "select count(*) from users") == [(1,)]
    assert rows(engine, "select email from identities") == [("anna.new@example.com",)]
    assert first.get("/api/me").json()["signed_in"]


def test_a_sign_in_works_once(person, google, engine):
    c = person()
    _, asked = start_google(c)
    google.claims = good_claims(asked)
    assert google_back(c, asked).status_code == 303
    again = google_back(c, asked)
    assert again.status_code == 410 and "expired" in again.text
    assert len(google.calls) == 1


def test_it_must_finish_in_the_browser_that_started_it(person, google, engine):
    """Otherwise someone could start a sign-in to their own account and get someone else to finish it."""
    _, asked = start_google(person())
    google.claims = good_claims(asked)
    other = person()
    r = google_back(other, asked)
    assert r.status_code == 403 and "same browser" in r.text
    assert google.calls == [] and other.get("/api/me").json() == {"signed_in": False}
    assert rows(engine, "select count(*) from sign_in_starts") == [(0,)]  # and it's used up


def test_a_sign_in_lasts_10_minutes(person, google, engine):
    c = person()
    _, asked = start_google(c)
    run(engine, "update sign_in_starts set expires_at = now() - interval '1 second'")
    google.claims = good_claims(asked)
    assert google_back(c, asked).status_code == 410 and google.calls == []


@pytest.mark.parametrize("changes", [
    {"iss": "https://accounts.elsewhere.example"},
    {"aud": "someone-elses-app"},
    {"aud": [GOOGLE_CLIENT_ID, "another-app"], "azp": "another-app"},
    {"exp": int(time.time()) - 600},
    {"iat": int(time.time()) + 3600},
    {"nonce": "not-the-nonce"},
    {"nonce": None},
    {"sub": None},
])
def test_tokens_that_dont_check_out_are_refused(person, google, engine, changes):
    c = person()
    _, asked = start_google(c)
    google.claims = good_claims(asked, **changes)
    r = google_back(c, asked)
    assert r.status_code == 502 and "didn’t work" in r.text
    assert c.get("/api/me").json() == {"signed_in": False}
    assert rows(engine, "select count(*) from users") == [(0,)]


@pytest.mark.parametrize("changes", [{"email_verified": False}, {"email_verified": None}])
def test_an_address_google_hasnt_verified_is_confirmed_by_email_first(person, google, sent, engine, changes):
    c = person()
    r = google_sign_in(c, google, **changes)
    assert r.status_code == 200 and "Check your email" in r.text and "anna@example.com" in r.text
    assert sent[-1]["to"] == "anna@example.com" and "with Google" in sent[-1]["text"]
    assert c.get("/api/me").json() == {"signed_in": False}
    assert rows(engine, "select count(*) from users") == [(0,)]


@pytest.mark.parametrize("changes", [{"email": None}, {"email": "not an address"}])
def test_no_email_address_from_google(person, google, sent, engine, changes):
    c = person()
    r = google_sign_in(c, google, **changes)
    assert r.status_code == 400 and "Google didn’t share your email address" in r.text
    assert "sign in with your email address" in r.text and sent == []
    assert rows(engine, "select count(*) from users") == [(0,)]


def test_a_token_that_isnt_a_jwt_is_refused(person, google, monkeypatch):
    monkeypatch.setattr(oauth, "post_form", lambda url, fields: {"id_token": "nonsense"})
    assert google_sign_in(person(), google).status_code == 502


def test_when_google_cant_be_reached(person, google):
    google.fail = "timed out"
    r = google_sign_in(person(), google)
    assert r.status_code == 502 and "timed out" not in r.text


def test_saying_no_to_google_changes_nothing(person, google):
    c = person()
    _, asked = start_google(c, next="/comments/technical")
    r = c.get("/api/auth/google/callback", params={"error": "access_denied", "state": asked["state"]})
    assert r.status_code == 400 and "nothing has changed" in r.text and 'href="/comments/technical"' in r.text
    assert google.calls == [] and c.get("/api/me").json() == {"signed_in": False}


def test_switched_off_until_both_settings_are_there(person, sent, monkeypatch):
    c = person()
    assert c.get("/api/auth/providers").json() == {"providers": []}
    r = c.get("/api/auth/google/start", follow_redirects=False)
    assert r.status_code == 503 and "isn’t switched on" in r.text
    monkeypatch.setenv("GOOGLE_CLIENT_ID", GOOGLE_CLIENT_ID)
    assert c.get("/api/auth/google/start", follow_redirects=False).status_code == 503
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    assert c.get("/api/auth/providers").json() == {"providers": [
        {"id": "google", "name": "Google", "start": "/api/auth/google/start"}]}
    assert c.get("/api/auth/google/start", follow_redirects=False).status_code == 303


def test_unknown_providers(person, google):
    assert person().get("/api/auth/myspace/start", follow_redirects=False).status_code == 404


def test_one_connection_cant_start_endless_sign_ins(person, google, monkeypatch):
    monkeypatch.setattr(oauth, "START_LIMIT", (timedelta(minutes=10), 2))
    c = person()
    start_google(c, ip="203.0.113.5")
    start_google(c, ip="203.0.113.5")
    r = c.get("/api/auth/google/start", headers={"X-Client-IP": "203.0.113.5"}, follow_redirects=False)
    assert r.status_code == 429
    start_google(c, ip="203.0.113.6")


def test_a_suspended_account_cant_sign_in(person, google, engine):
    google_sign_in(person(), google)
    run(engine, "update users set banned_at = now()")
    c = person()
    r = google_sign_in(c, google)
    assert r.status_code == 403 and "suspended" in r.text
    assert c.get("/api/me").json() == {"signed_in": False}


def test_signing_in_again_replaces_the_old_session(person, google, sent, engine):
    c = person("anna@example.com")
    google_sign_in(c, google)
    assert rows(engine, "select count(*) from sessions") == [(1,)]


# ---- the admin ------------------------------------------------------------------------------------------------------

def test_the_admins_google_account_gets_a_12_hour_admin_session(person, google, engine, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "Richard@Example.com")  # capitals don't matter
    c = person()
    r = google_sign_in(c, google, email=ADMIN_EMAIL, next="/admin")
    assert r.headers["Location"] == "/admin"
    session = next(x for x in r.headers.get_list("Set-Cookie") if x.startswith("hd_session="))
    assert "Max-Age=43200" in session
    [(is_admin, hours)] = rows(engine, "select is_admin, round(extract(epoch from expires_at - created_at) / 3600) "
                                       "from sessions")
    assert is_admin and hours == 12
    assert c.get("/api/me").json()["admin"] is True
    assert c.get("/api/admin/me").status_code == 200
    assert rows(engine, "select is_admin from users") == [(True,)]


def test_the_admins_email_link_never_opens_the_admin(person, google, sent, engine):
    """The admin signs in only with Google (which has 2-step verification), never an email link alone."""
    c = person()
    sign_in(c, sent, ADMIN_EMAIL)
    assert c.get("/api/me").json()["admin"] is False
    assert c.get("/api/admin/me").status_code == 401
    google_sign_in(person(), google, email=ADMIN_EMAIL)  # even once the account is an admin
    assert c.get("/api/admin/me").status_code == 401


def test_an_admin_session_ends_after_12_hours(admin, engine):
    assert admin.get("/api/admin/me").status_code == 200
    run(engine, "update sessions set expires_at = now() - interval '1 second'")
    assert admin.get("/api/admin/me").status_code == 401
    assert admin.get("/api/me").json() == {"signed_in": False}


def test_changing_admin_email_takes_the_admin_away(admin, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "someone.else@example.com")
    assert admin.get("/api/admin/me").status_code == 401
    monkeypatch.delenv("ADMIN_EMAIL")
    assert admin.get("/api/admin/me").status_code == 401


def test_other_google_accounts_are_never_admins(person, google):
    c = person()
    google_sign_in(c, google, email="richard@example.com.elsewhere.example")
    assert c.get("/api/admin/me").status_code == 401


def test_the_admins_address_must_be_verified_by_google(person, google, sent):
    c = person()
    r = google_sign_in(c, google, email=ADMIN_EMAIL, email_verified=False)
    assert "Check your email" in r.text
    assert c.get("/api/admin/me").status_code == 401


def test_sign_out(admin):
    assert admin.post("/api/auth/sign-out", headers=FROM_SITE).status_code == 200
    assert admin.get("/api/admin/me").status_code == 401
