import re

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
