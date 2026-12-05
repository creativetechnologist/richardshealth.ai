"""Signing in with Google (plan phase 5). Microsoft, LinkedIn and Facebook follow in phase 6, through the same routes.

1. The site's "Continue with Google" link opens /api/auth/google/start?next=<page>. The app remembers the sign-in
   (state, nonce and PKCE verifier) for 10 minutes, marks the browser with an hd_oauth cookie, and sends it to Google.
2. Google sends the browser back to /api/auth/google/callback with a one-time code. The sign-in works once, only
   in the browser that started it, so nobody can sign someone else in to an account of theirs.
3. The app swaps the code for Google's ID token, straight from Google over HTTPS (OpenID Connect Core 3.1.3.7: that
   connection is what proves the token came from Google, so its signature needn't be checked). The token must be
   for this site, unexpired, carry the nonce from step 1, and have an email address Google has verified.
4. The Google account joins the user with that email address, or makes a new one. Signed in lasts 30 days, except
   for the admin's account (ADMIN_EMAIL): that gets an admin session for 12 hours, the only way into /admin.
   Signing in with an email link never gives an admin session.
"""
import base64
import hashlib
import hmac
import html
import json
import logging
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import DEFAULT_NEXT, TOKEN, normalise_email, page, safe_next, valid_ip
from .config import settings
from .db import get_db
from .deps import current_session, now, start_session
from .models import ProviderAccount, SignInStart, User, UserSession
from .security import client_ip, hash_token, new_token

log = logging.getLogger("site_app.oauth")
router = APIRouter(prefix="/api/auth")

BROWSER_COOKIE = "hd_oauth"
START_MINUTES = 10
START_LIMIT = (timedelta(minutes=10), 20)  # sign-ins one connection can start in that time
CLOCK_SKEW = 120  # seconds of difference allowed between Google's clock and this one


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    auth_url: str
    token_url: str
    issuers: tuple[str, ...]
    scope: str

    def credentials(self) -> tuple[str | None, str | None]:
        s = settings()
        return {"google": (s.google_client_id, s.google_client_secret)}.get(self.id, (None, None))

    def switched_on(self) -> bool:
        return all(self.credentials())


GOOGLE = Provider(id="google", name="Google", auth_url="https://accounts.google.com/o/oauth2/v2/auth",
                  token_url="https://oauth2.googleapis.com/token",
                  issuers=("https://accounts.google.com", "accounts.google.com"), scope="openid email")
PROVIDERS = {p.id: p for p in (GOOGLE,)}


class SignInFailed(Exception):
    """The provider's answer couldn't be used. The message is for the log, never for the page."""


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def pkce_challenge(verifier: str) -> str:
    return b64url(hashlib.sha256(verifier.encode()).digest())


def callback_url(provider: Provider) -> str:
    return f"{settings().site_origin}/api/auth/{provider.id}/callback"


def post_form(url: str, fields: dict) -> dict:
    """POSTs a form to the provider over HTTPS (certificates checked) and returns its JSON answer."""
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)
    except urllib.error.HTTPError as err:
        raise SignInFailed(f"token endpoint answered {err.code}: {err.read()[:300]!r}")
    except (urllib.error.URLError, TimeoutError, ValueError) as err:
        raise SignInFailed(f"token endpoint unreachable: {err}")


def token_claims(id_token: str) -> dict:
    parts = (id_token or "").split(".")
    if len(parts) != 3:
        raise SignInFailed("the ID token isn't a JWT")
    try:
        claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except ValueError as err:
        raise SignInFailed(f"the ID token can't be read: {err}")
    if not isinstance(claims, dict):
        raise SignInFailed("the ID token has no claims")
    return claims


def checked_claims(provider: Provider, claims: dict, nonce: str) -> tuple[str, str]:
    """The provider's id for the account, and its verified email address. Raises SignInFailed otherwise."""
    client_id, _ = provider.credentials()
    t = time.time()
    aud = claims.get("aud")
    audiences = aud if isinstance(aud, list) else [aud]
    if claims.get("iss") not in provider.issuers:
        raise SignInFailed(f"wrong issuer {claims.get('iss')!r}")
    if client_id not in audiences or (len(audiences) > 1 and claims.get("azp") != client_id):
        raise SignInFailed("the ID token is for another app")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < t - CLOCK_SKEW:
        raise SignInFailed("the ID token has expired")
    if isinstance(claims.get("iat"), (int, float)) and claims["iat"] > t + CLOCK_SKEW:
        raise SignInFailed("the ID token was issued in the future")
    if not hmac.compare_digest(str(claims.get("nonce") or ""), nonce):
        raise SignInFailed("the nonce doesn't match")
    subject = str(claims.get("sub") or "")
    if not subject or len(subject) > 255:
        raise SignInFailed("no account id")
    if claims.get("email_verified") not in (True, "true"):
        raise SignInFailed("the email address isn't verified")
    email = normalise_email(claims.get("email") or "")
    if not email:
        raise SignInFailed("no usable email address")
    return subject, email


def find_provider(provider_id: str) -> Provider | None:
    return PROVIDERS.get(provider_id)


def back_link(next_path: str | None) -> str:
    href = html.escape(safe_next(next_path) or "/", quote=True)
    return f'<a class="btn" href="{href}">Back to Richard’s Health</a>'


def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@router.get("/providers")
def providers():
    """The sign-in providers that are switched on, for the site's sign-in boxes."""
    return {"providers": [{"id": p.id, "name": p.name, "start": f"/api/auth/{p.id}/start"}
                          for p in PROVIDERS.values() if p.switched_on()]}


@router.get("/{provider_id}/start")
def start(provider_id: str, request: Request, next: str | None = None, db: Session = Depends(get_db)):
    provider = find_provider(provider_id)
    if not provider:
        return page("That page isn’t here", "<p>Please go back and try again.</p>" + back_link(next), status=404)
    client_id, _ = provider.credentials()
    if not provider.switched_on():
        return page(f"{provider.name} sign-in isn’t switched on yet",
                    "<p>Please sign in with your email address instead.</p>" + back_link(next), status=503)
    db.execute(delete(SignInStart).where(SignInStart.expires_at < func.now()))
    ip = valid_ip(client_ip(request))
    window, most = START_LIMIT
    if ip and db.scalar(select(func.count()).select_from(SignInStart)
                        .where(SignInStart.ip == ip, SignInStart.created_at > func.now() - window)) >= most:
        db.commit()
        return page("Please wait a moment", "<p>Lots of sign-ins have been started from here. Please wait a few "
                                            "minutes and try again.</p>" + back_link(next), status=429)
    state, browser, nonce, verifier = new_token(), new_token(), new_token(), secrets.token_urlsafe(48)
    db.add(SignInStart(provider=provider.id, state_hash=hash_token(state), browser_hash=hash_token(browser),
                       nonce=nonce, verifier=verifier, next_path=safe_next(next), ip=ip,
                       expires_at=now() + timedelta(minutes=START_MINUTES)))
    db.commit()
    query = urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": callback_url(provider), "response_type": "code",
        "scope": provider.scope, "state": state, "nonce": nonce, "prompt": "select_account",
        "code_challenge": pkce_challenge(verifier), "code_challenge_method": "S256"})
    response = RedirectResponse(f"{provider.auth_url}?{query}", status_code=303)
    response.set_cookie(BROWSER_COOKIE, browser, max_age=START_MINUTES * 60, httponly=True,
                        secure=settings().cookie_secure, samesite="lax", path="/api/auth")
    return no_store(response)


def finished(response):
    response.delete_cookie(BROWSER_COOKIE, path="/api/auth", httponly=True, secure=settings().cookie_secure,
                           samesite="lax")
    return no_store(response)


def user_for(db: Session, provider: Provider, subject: str, email: str) -> User:
    """The user this provider account signs in as: the one it joined before, else the one with its (verified) email
    address, else a new one."""
    account = db.scalars(select(ProviderAccount).where(ProviderAccount.provider == provider.id,
                                                       ProviderAccount.subject == subject)).first()
    if account:
        account.email = email
        return db.get(User, account.user_id)
    db.execute(insert(User).values(email=email).on_conflict_do_nothing(index_elements=["email"]))
    user = db.scalars(select(User).where(User.email == email)).one()
    db.add(ProviderAccount(user_id=user.id, provider=provider.id, subject=subject, email=email))
    db.flush()
    return user


@router.get("/{provider_id}/callback")
def callback(provider_id: str, request: Request, code: str = "", state: str = "", error: str = "",
             old: UserSession | None = Depends(current_session), db: Session = Depends(get_db)):
    provider = find_provider(provider_id)
    if not provider:
        return page("That page isn’t here", "<p>Please go back and try again.</p>" + back_link(None), status=404)
    # use the sign-in up in one step, so the same answer from Google can't be used twice
    started = None
    if TOKEN.match(state or ""):
        started = db.execute(delete(SignInStart)
                             .where(SignInStart.state_hash == hash_token(state), SignInStart.provider == provider.id,
                                    SignInStart.expires_at > func.now())
                             .returning(SignInStart.browser_hash, SignInStart.nonce, SignInStart.verifier,
                                        SignInStart.next_path)).first()
        db.commit()
    if not started:
        return finished(page("This sign-in has expired", f"<p>Signing in with {provider.name} has to be finished "
                                                         "within 10 minutes. Please try again.</p>"
                             + back_link(None), status=410))
    browser_hash, nonce, verifier, next_path = started
    if not hmac.compare_digest(browser_hash, hash_token(request.cookies.get(BROWSER_COOKIE, ""))):
        return finished(page("Please try again", "<p>Signing in has to finish in the same browser it started in."
                                                 "</p>" + back_link(next_path), status=403))
    if error or not code or len(code) > 2000:
        return finished(page("You’re not signed in", f"<p>Signing in with {provider.name} didn’t finish, so "
                                                     "nothing has changed.</p>" + back_link(next_path), status=400))
    client_id, secret = provider.credentials()
    if not client_id or not secret:
        return finished(page(f"{provider.name} sign-in isn’t switched on yet", "<p>Please sign in with your "
                             "email address instead.</p>" + back_link(next_path), status=503))
    try:
        answer = post_form(provider.token_url, {
            "grant_type": "authorization_code", "code": code, "redirect_uri": callback_url(provider),
            "client_id": client_id, "client_secret": secret, "code_verifier": verifier})
        subject, email = checked_claims(provider, token_claims(answer.get("id_token")), nonce)
    except SignInFailed as err:
        log.warning("%s sign-in failed: %s", provider.id, err)
        return finished(page("That didn’t work", f"<p>Signing in with {provider.name} didn’t work just now. "
                                                 "Please try again.</p>" + back_link(next_path), status=502))
    try:
        user = user_for(db, provider, subject, email)
    except IntegrityError:  # the same account finished signing in twice at once
        db.rollback()
        return finished(page("Please try again", "<p>Something got in the way. Please try again.</p>"
                             + back_link(next_path), status=409))
    if user.banned_at:
        db.commit()
        return finished(page("You can’t sign in", "<p>This account has been suspended.</p>"
                             + back_link(None), status=403))
    admin_email = settings().admin_email
    admin = provider.id == "google" and bool(admin_email) and email == admin_email and user.email == admin_email
    if admin:
        user.is_admin = True
    if old:
        db.delete(old)  # the session this browser had before, if any
    response = RedirectResponse(safe_next(next_path) or DEFAULT_NEXT, status_code=303)
    start_session(db, user, response, admin=admin)
    db.commit()
    return finished(response)
