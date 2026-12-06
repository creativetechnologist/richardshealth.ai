"""Signing in with Google, Microsoft, LinkedIn or Facebook (plan phases 5 and 6). Each is switched on by its own pair
of settings (app/config.py), so any of them can be switched off without a change to the code.

1. The site's "Continue with ..." link opens /api/auth/<provider>/start?next=<page>. The app remembers the sign-in
   (state, nonce and PKCE verifier) for 10 minutes, marks the browser with an hd_oauth cookie, and sends it to the
   provider.
2. The provider sends the browser back to /api/auth/<provider>/callback with a one-time code. The sign-in works once,
   only in the browser that started it, so nobody can sign someone else in to an account of theirs.
3. The app swaps the code with the provider, straight over HTTPS, and finds out who signed in:
   - Google and Microsoft answer with an ID token. That connection is what proves the token came from them (OpenID
     Connect Core 3.1.3.7), so its signature needn't be checked. It must be for this site, unexpired, and carry the
     nonce from step 1. Microsoft's must also come from the account's own tenant.
   - LinkedIn: the app asks LinkedIn's userinfo address, with the access token.
   - Facebook: the app asks Facebook's Graph API, with the access token and its appsecret_proof.
4. A provider account signs in as the user it joined before. Otherwise:
   - if the provider says it has verified the email address (Google's and LinkedIn's email_verified, Microsoft's
     xms_edov), the account joins the user with that address, or makes a new one;
   - if not (Facebook never says), the app emails a sign-in link to the address first (app/auth.py). Using it in the
     same browser (its hd_link cookie) joins the provider account; in another browser it only signs in. So putting
     someone else's address on a Facebook account can't get anyone into their account here;
   - with no email address at all, the person is asked to share it, or to sign in with their email address.
5. Signed in lasts 30 days, except for the admin's account (ADMIN_EMAIL) signing in with Google: that gets an admin
   session for 12 hours, the only way into /admin. No other provider, and no email link, gives an admin session.
"""
import base64
import hashlib
import hmac
import html
import json
import logging
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import alerts
from .auth import (DEFAULT_NEXT, LINK_COOKIE, LINK_MINUTES, TOKEN, LinkRefused, issue_link, normalise_email, page,
                   safe_next, valid_ip)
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
# what providers send back when the person pressed Cancel or No: their choice, not a failure
CHOSE_NOT_TO = {"access_denied", "user_cancelled_login", "user_cancelled_authorize", "consent_required"}
CLOCK_SKEW = 120  # seconds of difference allowed between the provider's clock and this one
GRAPH = "https://graph.facebook.com/v27.0"  # Facebook's API version: each lasts about two years
GUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    auth_url: str
    token_url: str
    scope: str
    # how the app finds out who signed in: "id_token" (in the token endpoint's answer), "userinfo" (OpenID Connect's
    # userinfo address) or "graph" (Facebook's Graph API)
    style: str
    issuer: str = ""          # id_token: a pattern the token's issuer must match in full
    trust: str | None = None  # the provider's "this email address is verified" claim; None: never take its word
    pkce: bool = True
    nonce: bool = True        # id_token: sent at the start, must come back in the token
    prompt: str | None = None
    info_url: str | None = None
    again: tuple[tuple[str, str], ...] = ()  # added to the start to ask again for the email address

    def credentials(self) -> tuple[str | None, str | None]:
        return settings().sign_in.get(self.id, (None, None))

    def switched_on(self) -> bool:
        return all(self.credentials())


GOOGLE = Provider(
    id="google", name="Google", auth_url="https://accounts.google.com/o/oauth2/v2/auth",
    token_url="https://oauth2.googleapis.com/token", scope="openid email", style="id_token",
    issuer=r"https://accounts\.google\.com|accounts\.google\.com", trust="email_verified", prompt="select_account")
# "common" takes personal Microsoft accounts as well as work and school ones; the issuer names the account's tenant
MICROSOFT = Provider(
    id="microsoft", name="Microsoft", auth_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
    token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token", scope="openid email", style="id_token",
    issuer=rf"https://login\.microsoftonline\.com/(?P<tid>{GUID})/v2\.0",
    trust="xms_edov", prompt="select_account")
# LinkedIn offers PKCE only to apps it has approved, so the client secret and the state do that job here
LINKEDIN = Provider(
    id="linkedin", name="LinkedIn", auth_url="https://www.linkedin.com/oauth/v2/authorization",
    token_url="https://www.linkedin.com/oauth/v2/accessToken", scope="openid email", style="userinfo",
    info_url="https://api.linkedin.com/v2/userinfo", trust="email_verified", pkce=False, nonce=False)
FACEBOOK = Provider(
    id="facebook", name="Facebook", auth_url="https://www.facebook.com/v27.0/dialog/oauth",
    token_url=f"{GRAPH}/oauth/access_token", scope="email", style="graph", info_url=f"{GRAPH}/me",
    pkce=False, nonce=False, again=(("auth_type", "rerequest"),))
PROVIDERS = {p.id: p for p in (GOOGLE, MICROSOFT, LINKEDIN, FACEBOOK)}


class SignInFailed(Exception):
    """The provider's answer couldn't be used. The message is for the log, never for the page."""


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def pkce_challenge(verifier: str) -> str:
    return b64url(hashlib.sha256(verifier.encode()).digest())


def callback_url(provider: Provider) -> str:
    return f"{settings().site_origin}/api/auth/{provider.id}/callback"


def fetch(req: urllib.request.Request, what: str) -> dict:
    """Asks the provider over HTTPS (certificates checked) and returns its JSON answer. The log names only `what`,
    never the address, which can carry a secret."""
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            answer = json.load(r)
    except urllib.error.HTTPError as err:
        raise SignInFailed(f"{what} answered {err.code}: {err.read()[:300]!r}")
    except (urllib.error.URLError, TimeoutError, ValueError) as err:
        raise SignInFailed(f"{what} unreachable: {err}")
    if not isinstance(answer, dict):
        raise SignInFailed(f"{what} didn't answer with an object")
    return answer


def post_form(url: str, fields: dict) -> dict:
    return fetch(urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}), "token endpoint")


def get_json(url: str, params: dict | None = None, bearer: str | None = None) -> dict:
    headers = {"Accept": "application/json", **({"Authorization": f"Bearer {bearer}"} if bearer else {})}
    full = f"{url}?{urllib.parse.urlencode(params)}" if params else url
    return fetch(urllib.request.Request(full, headers=headers), urllib.parse.urlsplit(url).path)


def token_claims(id_token: str) -> dict:
    parts = (id_token or "").split(".") if isinstance(id_token, str) else []
    if len(parts) != 3:
        raise SignInFailed("the ID token isn't a JWT")
    try:
        claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except ValueError as err:
        raise SignInFailed(f"the ID token can't be read: {err}")
    if not isinstance(claims, dict):
        raise SignInFailed("the ID token has no claims")
    return claims


def account_details(provider: Provider, info: dict, id_key: str = "sub") -> tuple[str, str | None, bool]:
    """The provider's id for the account, its email address (None when there isn't a usable one), and whether the
    provider says it has verified that address."""
    subject = str(info.get(id_key) or "")
    if not subject or len(subject) > 255:
        raise SignInFailed("no account id")
    email = normalise_email(info["email"]) if isinstance(info.get("email"), str) else None
    verified = bool(email and provider.trust and info.get(provider.trust) in (True, "true"))
    return subject, email, verified


def checked_claims(provider: Provider, claims: dict, nonce: str) -> tuple[str, str | None, bool]:
    """An ID token's account details, once it checks out. Raises SignInFailed otherwise."""
    client_id, _ = provider.credentials()
    t = time.time()
    iss = claims.get("iss")
    issuer = re.fullmatch(provider.issuer, iss) if isinstance(iss, str) else None
    if not issuer or ("tid" in issuer.groupdict() and claims.get("tid") != issuer["tid"]):
        raise SignInFailed(f"wrong issuer {iss!r}")
    aud = claims.get("aud")
    audiences = aud if isinstance(aud, list) else [aud]
    if client_id not in audiences or (len(audiences) > 1 and claims.get("azp") != client_id):
        raise SignInFailed("the ID token is for another app")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < t - CLOCK_SKEW:
        raise SignInFailed("the ID token has expired")
    if isinstance(claims.get("iat"), (int, float)) and claims["iat"] > t + CLOCK_SKEW:
        raise SignInFailed("the ID token was issued in the future")
    if not hmac.compare_digest(str(claims.get("nonce") or ""), nonce):
        raise SignInFailed("the nonce doesn't match")
    return account_details(provider, claims)


def swap_code(provider: Provider, code: str, verifier: str) -> dict:
    client_id, secret = provider.credentials()
    fields = {"client_id": client_id, "client_secret": secret, "redirect_uri": callback_url(provider), "code": code}
    if provider.style == "graph":  # Facebook takes the swap as a GET
        return get_json(provider.token_url, fields)
    fields["grant_type"] = "authorization_code"
    if provider.pkce:
        fields["code_verifier"] = verifier
    return post_form(provider.token_url, fields)


def who_signed_in(provider: Provider, answer: dict, nonce: str) -> tuple[str, str | None, bool]:
    if provider.style == "id_token":
        return checked_claims(provider, token_claims(answer.get("id_token")), nonce)
    access = answer.get("access_token")
    if not isinstance(access, str) or not access:
        raise SignInFailed("no access token")
    if provider.style == "userinfo":
        return account_details(provider, get_json(provider.info_url, bearer=access))
    _, secret = provider.credentials()
    proof = hmac.new(secret.encode(), access.encode(), hashlib.sha256).hexdigest()
    info = get_json(provider.info_url, {"fields": "id,email", "access_token": access, "appsecret_proof": proof})
    return account_details(provider, info, id_key="id")


def find_provider(provider_id: str) -> Provider | None:
    return PROVIDERS.get(provider_id)


def back_link(next_path: str | None) -> str:
    href = html.escape(safe_next(next_path) or "/", quote=True)
    return f'<a class="btn" href="{href}">Back to Richard’s Health</a>'


def no_store(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


def start_link(provider: Provider, next_path: str | None, **extra) -> str:
    query = {**extra, **({"next": safe_next(next_path)} if safe_next(next_path) else {})}
    return f"/api/auth/{provider.id}/start" + (f"?{urllib.parse.urlencode(query)}" if query else "")


@router.get("/providers")
def providers():
    """The sign-in providers that are switched on, for the site's sign-in boxes."""
    return {"providers": [{"id": p.id, "name": p.name, "start": f"/api/auth/{p.id}/start"}
                          for p in PROVIDERS.values() if p.switched_on()]}


@router.get("/{provider_id}/start")
def start(provider_id: str, request: Request, next: str | None = None, again: str = "",
          db: Session = Depends(get_db)):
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
    fields = {"client_id": client_id, "redirect_uri": callback_url(provider), "response_type": "code",
              "scope": provider.scope, "state": state}
    if provider.nonce:
        fields["nonce"] = nonce
    if provider.prompt:
        fields["prompt"] = provider.prompt
    if provider.pkce:
        fields.update(code_challenge=pkce_challenge(verifier), code_challenge_method="S256")
    if again:
        fields.update(provider.again)
    response = RedirectResponse(f"{provider.auth_url}?{urllib.parse.urlencode(fields)}", status_code=303)
    response.set_cookie(BROWSER_COOKIE, browser, max_age=START_MINUTES * 60, httponly=True,
                        secure=settings().cookie_secure, samesite="lax", path="/api/auth")
    return no_store(response)


def finished(response):
    response.delete_cookie(BROWSER_COOKIE, path="/api/auth", httponly=True, secure=settings().cookie_secure,
                           samesite="lax")
    return no_store(response)


def joined_user(db: Session, provider: Provider, subject: str, email: str | None) -> User | None:
    """The user this provider account joined before, if any."""
    account = db.scalars(select(ProviderAccount).where(ProviderAccount.provider == provider.id,
                                                       ProviderAccount.subject == subject)).first()
    if not account:
        return None
    if email:
        account.email = email
    return db.get(User, account.user_id)


def join_by_email(db: Session, provider: Provider, subject: str, email: str) -> tuple[User, bool]:
    """Joins the provider account to the user with its (verified) email address, or a new one (then True)."""
    new = db.execute(insert(User).values(email=email).on_conflict_do_nothing(index_elements=["email"])
                     .returning(User.id)).first()
    user = db.scalars(select(User).where(User.email == email)).one()
    db.add(ProviderAccount(user_id=user.id, provider=provider.id, subject=subject, email=email))
    db.flush()
    return user, bool(new)


def no_email_page(provider: Provider, next_path: str | None):
    body = ("<p>An email address is needed to make your account. It’s only used to sign you in and, if you like, to "
            "tell you about replies. It’s never shown on the site.</p>")
    if provider.again:
        href = html.escape(start_link(provider, next_path, again="1"), quote=True)
        body += (f'<p><a class="btn" href="{href}">Share it from {provider.name}</a></p>'
                 "<p>Or sign in with your email address instead.</p>")
    else:
        body += "<p>Please sign in with your email address instead.</p>"
    return page(f"{provider.name} didn’t share your email address", body + back_link(next_path), status=400)


def confirm_by_email(request: Request, db: Session, provider: Provider, subject: str, email: str,
                     next_path: str | None):
    """The provider didn't vouch for the address, so a sign-in link goes to it first. The link joins the provider
    account only in this browser, which the hd_link cookie marks."""
    browser = new_token()
    try:
        issue_link(db, email, valid_ip(client_ip(request)), next_path, provider=provider.id, subject=subject,
                   browser_hash=hash_token(browser))
    except LinkRefused as err:
        return page("That didn’t work", f"<p>{html.escape(err.message)}</p>" + back_link(next_path),
                    status=err.status)
    response = page("Check your email", f"<p>{provider.name} didn’t confirm that {html.escape(email)} is yours, so "
                    "we’ve emailed it a link. Open the link in this browser within 15 minutes to finish signing in."
                    f"</p><p>You only need to do this once. After that, Continue with {provider.name} signs you "
                    "straight in.</p>" + back_link(next_path))
    response.set_cookie(LINK_COOKIE, browser, max_age=LINK_MINUTES * 60, httponly=True,
                        secure=settings().cookie_secure, samesite="lax", path="/api/auth")
    return response


@router.get("/{provider_id}/callback")
def callback(provider_id: str, request: Request, background: BackgroundTasks, code: str = "", state: str = "",
             error: str = "", old: UserSession | None = Depends(current_session), db: Session = Depends(get_db)):
    provider = find_provider(provider_id)
    if not provider:
        return page("That page isn’t here", "<p>Please go back and try again.</p>" + back_link(None), status=404)
    # use the sign-in up in one step, so the same answer from the provider can't be used twice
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
        if error not in CHOSE_NOT_TO:
            alerts.failure(f"{provider.name} sign-in failed", f"{provider.name} sent someone back without signing "
                           f"them in: {error[:100] or 'no code'}. This usually means its settings need a look.",
                           kind=f"{provider.id}-refused")
        return finished(page("You’re not signed in", f"<p>Signing in with {provider.name} didn’t finish, so "
                                                     "nothing has changed.</p>" + back_link(next_path), status=400))
    if not provider.switched_on():
        alerts.failure(f"{provider.name} sign-in isn’t switched on", f"Someone came back from {provider.name}, but "
                       f"its client ID or secret isn’t set on the site-app service.", kind=f"{provider.id}-off")
        return finished(page(f"{provider.name} sign-in isn’t switched on yet", "<p>Please sign in with your "
                             "email address instead.</p>" + back_link(next_path), status=503))
    try:
        subject, email, verified = who_signed_in(provider, swap_code(provider, code, verifier), nonce)
    except SignInFailed as err:
        log.warning("%s sign-in failed: %s", provider.id, err)
        alerts.failure(f"{provider.name} sign-in failed", f"Signing in with {provider.name} didn’t work: {err}. "
                       "The person was asked to try again.", kind=f"{provider.id}-failed")
        return finished(page("That didn’t work", f"<p>Signing in with {provider.name} didn’t work just now. "
                                                 "Please try again.</p>" + back_link(next_path), status=502))
    try:
        user = joined_user(db, provider, subject, email)
        if not user and not email:
            db.rollback()
            return finished(no_email_page(provider, next_path))
        if not user and not verified:
            db.rollback()
            return finished(confirm_by_email(request, db, provider, subject, email, next_path))
        new = False
        if not user:
            user, new = join_by_email(db, provider, subject, email)
    except IntegrityError:  # the same account finished signing in twice at once
        db.rollback()
        alerts.failure("a sign-in clashed", f"Someone’s {provider.name} sign-in finished twice at once, so they "
                       "were asked to try again.", kind="clash")
        return finished(page("Please try again", "<p>Something got in the way. Please try again.</p>"
                             + back_link(next_path), status=409))
    if user.banned_at:
        db.commit()
        background.add_task(alerts.suspended_tried, user.id, user.email)
        return finished(page("You can’t sign in", "<p>This account has been suspended.</p>"
                             + back_link(None), status=403))
    admin_email = settings().admin_email
    admin = (provider.id == "google" and verified and bool(admin_email) and email == admin_email
             and user.email == admin_email)
    if admin:
        user.is_admin = True
    if old:
        db.delete(old)  # the session this browser had before, if any
    response = RedirectResponse(safe_next(next_path) or DEFAULT_NEXT, status_code=303)
    start_session(db, user, response, admin=admin)
    db.commit()
    if new:
        background.add_task(alerts.signed_up, user.id, user.email, f"with {provider.name}")
    return finished(response)
