"""Signing in with Microsoft, LinkedIn or Facebook (plan phase 6), and confirming by email link an address a
provider didn't vouch for. The providers are faked (tests/helpers.py: FakeProviders)."""
import hashlib
import hmac
import time
from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from sqlalchemy import text

from app import auth, oauth
from tests.helpers import (ACCESS_TOKEN, ADMIN_EMAIL, CLIENT_IDS, SECRETS, come_back, press_sign_in, sign_in,
                           start_with, token_in)

CONSUMER = "9188040d-6c67-4c5b-b112-36a304b66dad"  # the tenant every personal Microsoft account belongs to
WORK = "72f988bf-86f1-41af-91ab-2d7cd011db47"


def rows(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).all()


def where(r):
    u = urlsplit(r.headers["Location"])
    return f"{u.scheme}://{u.netloc}{u.path}"


def ms_claims(asked, email="anna@example.com", sub="ms-anna", tid=CONSUMER, **changes):
    now = time.time()
    claims = {"ver": "2.0", "iss": f"https://login.microsoftonline.com/{tid}/v2.0", "tid": tid,
              "aud": CLIENT_IDS["microsoft"], "sub": sub, "email": email, "xms_edov": True, "nonce": asked["nonce"],
              "iat": int(now), "exp": int(now) + 3600}
    claims.update(changes)
    return {k: v for k, v in claims.items() if v is not None}


def answer(provider, asked, email="anna@example.com", sub=None, **changes):
    """What the provider says about the account."""
    if provider == "microsoft":
        return "claims", ms_claims(asked, email, sub or "ms-anna", **changes)
    if provider == "linkedin":
        info = {"sub": sub or "li-anna", "email": email, "email_verified": True, "name": "Anna Example"}
    else:
        info = {"id": sub or "fb-anna", "email": email}
    info.update(changes)
    return "info", {k: v for k, v in info.items() if v is not None}


def sign_in_with(client, fake, provider, next=None, **details):
    _, asked = start_with(client, provider, next)
    setattr(fake, *answer(provider, asked, **details))
    return come_back(client, provider, asked)


def cookie(r, name):
    return next((c for c in r.headers.get_list("Set-Cookie") if c.startswith(f"{name}=")), None)


def signed_in_as(client):
    me = client.get("/api/me").json()
    return me.get("email") if me["signed_in"] else None


# ---- which ways to sign in are offered -----------------------------------------------------------------------------

def test_each_provider_is_switched_on_by_its_own_settings(person, sent, monkeypatch):
    c = person()
    monkeypatch.setenv("FACEBOOK_CLIENT_ID", CLIENT_IDS["facebook"])
    monkeypatch.setenv("FACEBOOK_CLIENT_SECRET", SECRETS["facebook"])
    monkeypatch.setenv("LINKEDIN_CLIENT_ID", CLIENT_IDS["linkedin"])  # no secret: still off
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", CLIENT_IDS["microsoft"])
    monkeypatch.setenv("MICROSOFT_CLIENT_SECRET", SECRETS["microsoft"])
    assert c.get("/api/auth/providers").json() == {"providers": [
        {"id": "microsoft", "name": "Microsoft", "start": "/api/auth/microsoft/start"},
        {"id": "facebook", "name": "Facebook", "start": "/api/auth/facebook/start"}]}
    r = c.get("/api/auth/linkedin/start", follow_redirects=False)
    assert r.status_code == 503 and "LinkedIn sign-in isn’t switched on" in r.text


def test_all_four_in_order(person, providers):
    assert [p["name"] for p in person().get("/api/auth/providers").json()["providers"]] == [
        "Google", "Microsoft", "LinkedIn", "Facebook"]


# ---- Microsoft -----------------------------------------------------------------------------------------------------

def test_microsoft_start(person, providers):
    r, asked = start_with(person(), "microsoft", next="/comments/site")
    assert where(r) == "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
    assert asked["client_id"] == CLIENT_IDS["microsoft"] and asked["scope"] == "openid email"
    assert asked["redirect_uri"] == "https://richardshealth.ai/api/auth/microsoft/callback"
    assert asked["response_type"] == "code" and "response_mode" not in asked  # back as a GET, so the cookie comes
    assert asked["prompt"] == "select_account" and len(asked["nonce"]) >= 40
    assert asked["code_challenge_method"] == "S256" and asked["code_challenge"]


@pytest.mark.parametrize("tid", [CONSUMER, WORK])
def test_signing_in_with_microsoft(person, providers, engine, tid):
    first = person("anna@example.com", "Anna")
    c = person()
    r = sign_in_with(c, providers, "microsoft", next="/comments/site", email="Anna@Example.com", tid=tid)
    assert r.status_code == 303 and r.headers["Location"] == "/comments/site"
    assert c.get("/api/me").json()["display_name"] == "Anna"  # joined the account with the same address
    assert rows(engine, "select provider, subject, email from identities") == [
        ("microsoft", "ms-anna", "anna@example.com")]
    [(url, fields)] = providers.calls
    assert url == "https://login.microsoftonline.com/common/oauth2/v2.0/token"
    assert fields["client_id"] == CLIENT_IDS["microsoft"] and fields["client_secret"] == SECRETS["microsoft"]
    assert fields["grant_type"] == "authorization_code" and fields["code_verifier"]
    assert first.get("/api/me").json()["signed_in"]


@pytest.mark.parametrize("changes", [
    {"tid": WORK},  # the issuer names another tenant
    {"iss": "https://login.microsoftonline.com/common/v2.0"},
    {"iss": f"https://login.microsoftonline.com.elsewhere.example/{CONSUMER}/v2.0"},
    {"iss": f"https://sts.windows.net/{CONSUMER}/"},  # a version 1 token
    {"aud": CLIENT_IDS["google"]},
    {"nonce": "not-the-nonce"},
    {"exp": int(time.time()) - 600},
    {"sub": None},
])
def test_microsoft_tokens_that_dont_check_out(person, providers, engine, changes):
    c = person()
    _, asked = start_with(c, "microsoft")
    providers.claims = ms_claims(asked, **changes)
    if "tid" in changes:
        providers.claims["iss"] = f"https://login.microsoftonline.com/{CONSUMER}/v2.0"
    r = come_back(c, "microsoft", asked)
    assert r.status_code == 502 and "didn’t work" in r.text
    assert signed_in_as(c) is None and rows(engine, "select count(*) from users") == [(0,)]


@pytest.mark.parametrize("changes", [{"xms_edov": None}, {"xms_edov": False}, {"xms_edov": "0"}])
def test_microsoft_without_a_verified_domain_confirms_by_email(person, providers, sent, engine, changes):
    c = person()
    r = sign_in_with(c, providers, "microsoft", **changes)
    assert r.status_code == 200 and "Check your email" in r.text
    assert "Microsoft didn’t confirm that anna@example.com is yours" in r.text
    assert "with Microsoft" in sent[-1]["text"] and rows(engine, "select count(*) from users") == [(0,)]


def test_microsoft_never_opens_the_admin(person, providers):
    c = person()
    assert sign_in_with(c, providers, "microsoft", email=ADMIN_EMAIL).status_code == 303
    assert c.get("/api/me").json()["admin"] is False and c.get("/api/admin/me").status_code == 401


# ---- LinkedIn ------------------------------------------------------------------------------------------------------

def test_linkedin_start(person, providers):
    r, asked = start_with(person(), "linkedin")
    assert where(r) == "https://www.linkedin.com/oauth/v2/authorization"
    assert asked["client_id"] == CLIENT_IDS["linkedin"] and asked["scope"] == "openid email"
    assert asked["redirect_uri"] == "https://richardshealth.ai/api/auth/linkedin/callback"
    for absent in ("code_challenge", "nonce", "prompt"):  # LinkedIn's sign-in takes none of these
        assert absent not in asked


def test_signing_in_with_linkedin(person, providers, engine):
    c = person()
    r = sign_in_with(c, providers, "linkedin")
    assert r.status_code == 303 and signed_in_as(c) == "anna@example.com"
    swap, info = providers.calls
    assert swap[0] == "https://www.linkedin.com/oauth/v2/accessToken" and "code_verifier" not in swap[1]
    assert swap[1]["client_secret"] == SECRETS["linkedin"] and swap[1]["grant_type"] == "authorization_code"
    assert info == ("https://api.linkedin.com/v2/userinfo", {"bearer": ACCESS_TOKEN})
    assert rows(engine, "select provider, subject from identities") == [("linkedin", "li-anna")]


@pytest.mark.parametrize("changes", [{"email_verified": False}, {"email_verified": "false"}, {"email_verified": None}])
def test_linkedin_unverified_confirms_by_email(person, providers, sent, changes):
    r = sign_in_with(person(), providers, "linkedin", **changes)
    assert "Check your email" in r.text and "with LinkedIn" in sent[-1]["text"]


def test_no_access_token(person, providers, monkeypatch):
    monkeypatch.setattr(oauth, "post_form", lambda url, fields: {"token_type": "Bearer"})
    assert sign_in_with(person(), providers, "linkedin").status_code == 502


def test_when_linkedin_cant_be_reached(person, providers):
    providers.fail = "userinfo answered 500"
    r = sign_in_with(person(), providers, "linkedin")
    assert r.status_code == 502 and "500" not in r.text


# ---- Facebook ------------------------------------------------------------------------------------------------------

def test_facebook_start(person, providers):
    c = person()
    r, asked = start_with(c, "facebook")
    assert where(r) == "https://www.facebook.com/v27.0/dialog/oauth"
    assert asked["client_id"] == CLIENT_IDS["facebook"] and asked["scope"] == "email"
    assert asked["redirect_uri"] == "https://richardshealth.ai/api/auth/facebook/callback"
    assert asked["response_type"] == "code" and "auth_type" not in asked
    for absent in ("code_challenge", "nonce", "prompt"):
        assert absent not in asked
    _, again = start_with(c, "facebook", again="1")  # asking again for the email address
    assert again["auth_type"] == "rerequest"


def test_facebook_is_asked_with_the_app_secret_proof(person, providers):
    sign_in_with(person(), providers, "facebook")
    swap, me = providers.calls
    assert swap == ("https://graph.facebook.com/v27.0/oauth/access_token", {
        "client_id": CLIENT_IDS["facebook"], "client_secret": SECRETS["facebook"], "code": "code-from-the-provider",
        "redirect_uri": "https://richardshealth.ai/api/auth/facebook/callback"})
    proof = hmac.new(SECRETS["facebook"].encode(), ACCESS_TOKEN.encode(), hashlib.sha256).hexdigest()
    assert me == ("https://graph.facebook.com/v27.0/me",
                  {"fields": "id,email", "access_token": ACCESS_TOKEN, "appsecret_proof": proof})


def test_facebooks_address_is_always_confirmed_by_email_first(person, providers, sent, engine):
    c = person()
    r = sign_in_with(c, providers, "facebook", next="/comments/site", email_verified=True)  # never taken on trust
    assert r.status_code == 200 and "Check your email" in r.text and 'href="/comments/site"' in r.text
    link = cookie(r, "hd_link")
    assert "HttpOnly" in link and "Secure" in link and "Path=/api/auth" in link and "Max-Age=900" in link
    assert "Max-Age=0" in cookie(r, "hd_oauth")
    [email] = sent
    assert email["to"] == "anna@example.com" and email["subject"] == "Confirm your email address for Richard’s Health"
    assert "started signing in to Richard’s Health with Facebook" in email["text"]
    assert "same browser" in email["text"] and "If it wasn’t you" in email["text"]
    assert signed_in_as(c) is None
    assert rows(engine, "select count(*) from users") == [(0,)] and rows(engine, "select count(*) from identities") == [(0,)]
    [(provider, subject, browser_hash)] = rows(engine, "select provider, subject, browser_hash from login_links")
    assert provider == "facebook" and subject == "fb-anna" and len(browser_hash) == 64


def test_confirming_in_the_same_browser_joins_the_facebook_account(person, providers, sent, engine):
    c = person()
    sign_in_with(c, providers, "facebook", next="/comments/site")
    token = token_in(sent[-1])
    shown = c.get("/api/auth/sign-in", params={"token": token})
    assert "After this, Continue with Facebook signs you straight in." in shown.text
    r = press_sign_in(c, token)
    assert r.status_code == 303 and r.headers["Location"] == "/comments/site"
    assert "Max-Age=0" in cookie(r, "hd_link")
    assert signed_in_as(c) == "anna@example.com"
    [(user_id,)] = rows(engine, "select id from users")
    assert rows(engine, "select user_id, provider, subject from identities") == [(user_id, "facebook", "fb-anna")]
    # from now on, Facebook signs straight in, even in another browser, and even without sharing the address again
    other = person()
    sent.clear()
    assert sign_in_with(other, providers, "facebook", email=None).status_code == 303
    assert signed_in_as(other) == "anna@example.com" and sent == []


def test_confirming_in_another_browser_only_signs_in(person, providers, sent, engine):
    """Someone puts Anna's address on their own Facebook account. Anna gets the email and uses it: she is signed in,
    but their Facebook account isn't joined to hers, and they're no further on."""
    anna = person("anna@example.com", "Anna")
    mallory = person()
    sent.clear()
    r = sign_in_with(mallory, providers, "facebook", sub="fb-mallory")
    assert "Check your email" in r.text and signed_in_as(mallory) is None
    token = token_in(sent[-1])
    shown = anna.get("/api/auth/sign-in", params={"token": token})
    assert "open this link in the browser where you chose Continue with Facebook" in shown.text
    assert press_sign_in(anna, token).status_code == 303
    assert signed_in_as(anna) == "anna@example.com"
    assert rows(engine, "select count(*) from identities") == [(0,)]
    sign_in_with(mallory, providers, "facebook", sub="fb-mallory")  # trying again just emails Anna again
    assert signed_in_as(mallory) is None and len(sent) == 2


def test_a_link_from_one_sign_in_doesnt_join_another(person, providers, sent, engine):
    """The cookie is for this browser's latest Facebook sign-in only."""
    c = person()
    sign_in_with(c, providers, "facebook", sub="fb-one")
    first = token_in(sent[-1])
    sign_in_with(c, providers, "facebook", sub="fb-two")
    assert press_sign_in(c, first).status_code == 303
    assert rows(engine, "select count(*) from identities") == [(0,)]


def test_no_email_address_from_facebook(person, providers, sent, engine):
    c = person()
    r = sign_in_with(c, providers, "facebook", next="/comments/site", email=None)
    assert r.status_code == 400 and "Facebook didn’t share your email address" in r.text
    assert 'href="/api/auth/facebook/start?again=1&amp;next=%2Fcomments%2Fsite"' in r.text
    assert sent == [] and rows(engine, "select count(*) from users") == [(0,)]


def test_confirmation_emails_count_towards_the_limits(person, providers, sent, monkeypatch):
    monkeypatch.setattr(auth, "LIMITS", [("email", timedelta(minutes=15), 1)])
    c = person()
    sign_in_with(c, providers, "facebook")
    r = sign_in_with(c, providers, "facebook")
    assert r.status_code == 429 and "a lot of sign-in links" in r.text
    assert [e["tag"] for e in sent] == ["sign-in", "failure"]  # the second: the limit, to Richard
    assert cookie(r, "hd_link") is None


def test_when_the_confirmation_email_cant_be_sent(person, providers, monkeypatch, engine):
    from app import mail

    def broken(*args, **kwargs):
        raise RuntimeError("Postmark is down")
    monkeypatch.setattr(mail, "send", broken)
    r = sign_in_with(person(), providers, "facebook")
    assert r.status_code == 502 and "couldn’t send the email" in r.text
    assert rows(engine, "select count(*) from login_links") == [(0,)]


def test_facebook_never_opens_the_admin(person, providers, sent):
    c = person()
    sign_in_with(c, providers, "facebook", email=ADMIN_EMAIL)
    press_sign_in(c, token_in(sent[-1]))
    assert signed_in_as(c) == ADMIN_EMAIL and c.get("/api/admin/me").status_code == 401
    assert sign_in_with(c, providers, "facebook", email=ADMIN_EMAIL).status_code == 303  # now joined
    assert c.get("/api/admin/me").status_code == 401


def test_a_suspended_account_cant_confirm(person, providers, sent, engine):
    person("anna@example.com", "Anna")
    with engine.begin() as conn:
        conn.execute(text("update users set banned_at = now()"))
    c = person()
    sign_in_with(c, providers, "facebook")
    r = press_sign_in(c, token_in(sent[-1]))
    assert r.status_code == 403 and rows(engine, "select count(*) from identities") == [(0,)]


def test_plain_sign_in_links_are_unchanged(person, sent):
    c = person()
    sign_in(c, sent)
    assert sent[-1]["subject"] == "Your sign-in link for Richard’s Health"
    shown = c.get("/api/auth/sign-in", params={"token": token_in(sent[-1])})
    assert "Facebook" not in shown.text
