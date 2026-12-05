import base64
import json
import re
import time
import urllib.parse

from tests.conftest import FROM_SITE, ORIGIN


def ask_for_link(client, email="anna@example.com", next=None, ip=None):
    headers = dict(FROM_SITE, **({"X-Client-IP": ip} if ip else {}))
    return client.post("/api/auth/email-link", json={"email": email, "next": next}, headers=headers)


def token_in(email):
    return re.search(r"/api/auth/sign-in\?token=([A-Za-z0-9_-]+)", email["text"]).group(1)


def press_sign_in(client, token, origin=ORIGIN):
    return client.post("/api/auth/sign-in", data={"token": token}, headers={"Origin": origin}, follow_redirects=False)


def sign_in(client, sent, email="anna@example.com", next=None):
    assert ask_for_link(client, email, next).status_code == 202
    r = press_sign_in(client, token_in(sent[-1]))
    assert r.status_code == 303, r.text
    return r


# ---- signing in with Google, Microsoft, LinkedIn or Facebook, all faked (tests never reach the internet) -----------

GOOGLE_CLIENT_ID = "test-client.apps.googleusercontent.com"
CLIENT_IDS = {"google": GOOGLE_CLIENT_ID, "microsoft": "0a1b2c3d-1111-2222-3333-444455556666",
              "linkedin": "linkedin-test-client", "facebook": "1234567890123456"}
SECRETS = {"google": "test-secret", "microsoft": "microsoft-secret", "linkedin": "linkedin-secret",
           "facebook": "facebook-secret"}
ADMIN_EMAIL = "richard@example.com"


def jwt(claims: dict) -> str:
    """An ID token as Google's token endpoint returns it. Its signature isn't checked (see app/oauth.py)."""
    def part(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    return f"{part({'alg': 'RS256', 'kid': 'test'})}.{part(claims)}.c2lnbmF0dXJl"


ACCESS_TOKEN = "access-token-from-the-provider"


class FakeProviders:
    """Stands in for the providers' token endpoints and APIs. Before the callback, set .claims (the ID token Google
    or Microsoft sends) or .info (what LinkedIn's userinfo or Facebook's Graph API says), or .fail.
    .calls lists what the app asked: (address, the form or query fields, with any bearer token as "bearer")."""
    def __init__(self):
        self.claims, self.info, self.calls, self.fail = {}, {}, [], None

    def answer(self, url, fields):
        from app.oauth import SignInFailed
        self.calls.append((url, fields))
        if self.fail:
            raise SignInFailed(self.fail)
        if url.endswith(("/token", "/accessToken", "/oauth/access_token")):
            return {"access_token": ACCESS_TOKEN, "id_token": jwt(self.claims), "token_type": "Bearer"}
        return dict(self.info)

    def post_form(self, url, fields):
        return self.answer(url, dict(fields))

    def get_json(self, url, params=None, bearer=None):
        return self.answer(url, dict(params or {}, **({"bearer": bearer} if bearer else {})))


def start_with(client, provider, next=None, ip=None, **params):
    r = client.get(f"/api/auth/{provider}/start", params=dict(params, **({"next": next} if next else {})),
                   follow_redirects=False, headers={"X-Client-IP": ip} if ip else {})
    assert r.status_code == 303, r.text
    return r, dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["Location"]).query))


def come_back(client, provider, asked: dict, code="code-from-the-provider", **params):
    return client.get(f"/api/auth/{provider}/callback", params={"code": code, "state": asked["state"], **params},
                      follow_redirects=False)


def start_google(client, next=None, ip=None):
    return start_with(client, "google", next, ip)


def good_claims(asked: dict, email="anna@example.com", sub="google-anna", **changes) -> dict:
    now = time.time()
    claims = {"iss": "https://accounts.google.com", "aud": GOOGLE_CLIENT_ID, "azp": GOOGLE_CLIENT_ID, "sub": sub,
              "email": email, "email_verified": True, "nonce": asked["nonce"], "iat": int(now), "exp": int(now) + 3600}
    claims.update(changes)
    return {k: v for k, v in claims.items() if v is not None}


def google_back(client, asked: dict, code="code-from-google", **params):
    return client.get("/api/auth/google/callback", params={"code": code, "state": asked["state"], **params},
                      follow_redirects=False)


def google_sign_in(client, google, email="anna@example.com", sub="google-anna", next=None, **changes):
    _, asked = start_google(client, next)
    google.claims = good_claims(asked, email, sub, **changes)
    return google_back(client, asked)
