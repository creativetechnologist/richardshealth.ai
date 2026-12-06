"""Signing in with an email link (plan phase 2).

1. The site's page sends an email address to POST /api/auth/email-link.
2. The app emails a one-time link to /api/auth/sign-in?token=..., valid for 15 minutes.
3. Opening the link shows a "Sign in" button. Pressing it (a POST) uses up the link and signs the person in.
   The button is there because some email systems open links to scan them, which would otherwise use them up.
4. The first sign-in with an address makes the account. Signed in lasts 30 days.

The same links confirm an email address that a sign-in provider didn't vouch for (app/oauth.py). Such a link also
joins the provider account to the user, but only when it is used in the browser that signed in with the provider.
"""
import hmac
import html
import ipaddress
import logging
import re
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import alerts, mail
from .config import SIGN_IN_PROVIDERS, settings
from .db import get_db
from .deps import current_session, end_session, now, start_session
from .models import LoginLink, ProviderAccount, Report, User, UserSession
from .security import client_ip, hash_token, new_token, require_site_request, same_origin

log = logging.getLogger("site_app.auth")
router = APIRouter(prefix="/api/auth")

LINK_MINUTES = 15
DEFAULT_NEXT = "/comments"
# (what is counted, over how long, how many links): stops the form being used to flood someone's inbox
LIMITS = [("email", timedelta(minutes=15), 3), ("email", timedelta(days=1), 10), ("ip", timedelta(hours=1), 10)]
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TOKEN = re.compile(r"^[A-Za-z0-9_-]{20,100}$")
KEEP_LINKS = timedelta(days=7)  # sign-in links (with the email address and IP) are deleted after a week
KEEP_REPORT_IPS = timedelta(days=30)  # the IP address kept with a report (privacy policy, "How long it is kept")
# marks the browser that signed in with a provider whose email address is being confirmed by email link
LINK_COOKIE = "hd_link"


def normalise_email(value: str) -> str | None:
    email = (value or "").strip().lower()
    return email if len(email) <= 254 and EMAIL.match(email) else None


def safe_next(path: str | None) -> str | None:
    """Only a page on this site: /something, never //other-site or a full address."""
    if not path or len(path) > 300 or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return None
    if any(ord(c) < 32 for c in path):
        return None
    return path


def valid_ip(value: str | None) -> str | None:
    try:
        return str(ipaddress.ip_address(value)) if value else None
    except ValueError:
        return None


def tidy_up(db: Session) -> None:
    """Deletes what the privacy policy says isn't kept. Runs whenever a sign-in link is asked for or a post reported."""
    db.execute(delete(LoginLink).where(LoginLink.created_at < func.now() - KEEP_LINKS))
    db.execute(delete(UserSession).where(UserSession.expires_at < func.now() - timedelta(days=1)))
    db.execute(update(Report).where(Report.ip.is_not(None), Report.created_at < func.now() - KEEP_REPORT_IPS)
               .values(ip=None))


def sign_in_email(link: str, provider: str | None = None) -> tuple[str, str, str]:
    name = SIGN_IN_PROVIDERS.get(provider or "")
    if name:  # confirming the address a provider gave
        subject = "Confirm your email address for Richard’s Health"
        intro = (f"You (or someone using your email address) started signing in to Richard’s Health with {name}. "
                 "To finish, open this link in the same browser:")
        button = "Finish signing in"
        ignore = "If it wasn’t you, you can ignore this email: nobody can sign in without the link."
    else:
        subject = "Your sign-in link for Richard’s Health"
        intro = "Here’s your link to sign in to Richard’s Health:"
        button = "Sign in"
        ignore = "If you didn’t ask for it, you can ignore this email: nobody can sign in without the link."
    text = (f"Hello,\n\n{intro}\n\n{link}\n\nIt works once, for the next 15 minutes. {ignore}\n\n"
            "Richard’s Health\nhttps://richardshealth.ai\n")
    safe = html.escape(link, quote=True)
    body = (f'<p>Hello,</p><p>{html.escape(intro)}</p>'
            f'<p><a href="{safe}" style="display:inline-block;padding:10px 18px;background:#2e3348;color:#ffffff;'
            f'text-decoration:none;border-radius:8px">{button}</a></p>'
            f'<p>It works once, for the next 15 minutes. {html.escape(ignore)}</p><p>Richard’s Health<br>'
            f'<a href="https://richardshealth.ai">richardshealth.ai</a></p>')
    return subject, text, body


class LinkRefused(Exception):
    """A sign-in link couldn't be sent. The message is for the person."""
    def __init__(self, status: int, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.status, self.message, self.retry_after = status, message, retry_after


def issue_link(db: Session, email: str, ip: str | None, next_path: str | None, provider: str | None = None,
               subject: str | None = None, browser_hash: str | None = None) -> None:
    """Emails a one-time sign-in link, within the limits. With provider, subject and browser_hash, the link also
    confirms that provider account's email address (app/oauth.py)."""
    tidy_up(db)
    for what, window, most in LIMITS:
        if what == "ip" and not ip:
            continue
        column, value = (LoginLink.email, email) if what == "email" else (LoginLink.ip, ip)
        count = db.scalar(select(func.count()).select_from(LoginLink)
                          .where(column == value, LoginLink.created_at > func.now() - window))
        if count >= most:
            db.commit()
            alerts.failure("too many sign-in links", f"{email if what == 'email' else 'One connection'} asked for "
                           f"more sign-in links than the limit allows, so they were refused for a while. If this "
                           f"keeps happening, someone may be trying to flood an inbox.", kind=f"limit-{what}")
            raise LinkRefused(429, "You’ve asked for a lot of sign-in links. Please wait a while and try again.",
                              int(window.total_seconds()))
    token = new_token()
    link = LoginLink(email=email, token_hash=hash_token(token), ip=ip, next_path=safe_next(next_path),
                     expires_at=now() + timedelta(minutes=LINK_MINUTES), provider=provider, subject=subject,
                     browser_hash=browser_hash)
    db.add(link)
    db.commit()
    subject_line, text, html_body = sign_in_email(f"{settings().site_origin}/api/auth/sign-in?token={token}", provider)
    try:
        mail.send(email, subject_line, text, html_body, tag="sign-in")
    except Exception as err:
        db.delete(link)
        db.commit()
        if isinstance(err, mail.MailNotConfigured):
            alerts.failure("sign-in emails aren’t switched on", f"{email} tried to sign in, but sign-in emails "
                           "can’t be sent because POSTMARK_SERVER_TOKEN isn’t set on the site-app service.",
                           kind="mail-not-configured")
            raise LinkRefused(503, "Signing in isn’t switched on yet. Please try again later.")
        log.exception("sign-in email failed")
        alerts.failure("a sign-in email didn’t send", f"Postmark didn’t send the sign-in email to {email} "
                       f"({type(err).__name__}). They were asked to try again in a minute.", kind="mail-failed")
        raise LinkRefused(502, "We couldn’t send the email just now. Please try again in a minute.")


class LinkRequest(BaseModel):
    email: str
    next: str | None = None


@router.post("/email-link", status_code=202, dependencies=[Depends(require_site_request)])
def request_link(body: LinkRequest, request: Request, db: Session = Depends(get_db)):
    email = normalise_email(body.email)
    if not email:
        raise HTTPException(422, "Please enter a valid email address.")
    try:
        issue_link(db, email, valid_ip(client_ip(request)), body.next)
    except LinkRefused as err:
        headers = {"Retry-After": str(err.retry_after)} if err.retry_after else None
        return JSONResponse({"error": err.message}, status_code=err.status, headers=headers)
    return {"ok": True, "message": "Check your email for a sign-in link. It works once, for the next 15 minutes."}


# The page the emailed link opens. It is plain and self-contained; the site's own pages (phase 4) link here.
PAGE = """<!DOCTYPE html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>{tab}</title>
<style>
  :root {{ color-scheme: light dark; --bg: #ffffff; --fg: #2e3348; --muted: #62677c; --btn: #2e3348; --btn-fg: #ffffff; }}
  @media (prefers-color-scheme: dark) {{ :root {{ --bg: #1c2030; --fg: #f4f4ee; --muted: #a5a9ba; --btn: #f4f4ee; --btn-fg: #1c2030; }} }}
  body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; background: var(--bg); color: var(--fg);
         font: 17px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }}
  main {{ max-width: 26rem; padding: 2rem 1.5rem; }}
  h1 {{ font-size: 1.5rem; line-height: 1.25; margin: 0 0 .75rem; }}
  p {{ margin: 0 0 1.25rem; color: var(--muted); }}
  button, .btn {{ font: inherit; font-weight: 600; padding: .65rem 1.4rem; border: 0; border-radius: 8px; cursor: pointer;
                  background: var(--btn); color: var(--btn-fg); text-decoration: none; display: inline-block; }}
  button:focus-visible, .btn:focus-visible {{ outline: 3px solid #3d7fd9; outline-offset: 3px; }}
</style></head>
<body><main><h1>{title}</h1>{body}</main></body></html>"""

HOME = '<a class="btn" href="/">Back to Richard’s Health</a>'


def page(title: str, body: str, status: int = 200) -> HTMLResponse:
    tab = title if "Richard’s Health" in title else f"{title} · Richard’s Health"
    return HTMLResponse(PAGE.format(title=html.escape(title), tab=html.escape(tab), body=body), status_code=status,
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "same-origin"})


def expired_page() -> HTMLResponse:
    return page("This link has expired", "<p>Sign-in links work once, for 15 minutes. Go back to the site and ask "
                                         "for a new one.</p>" + HOME, status=410)


def same_browser(request: Request, browser_hash: str | None) -> bool:
    """The link is being used in the browser that signed in with the provider (its hd_link cookie)."""
    cookie = request.cookies.get(LINK_COOKIE, "")
    return bool(browser_hash and cookie and hmac.compare_digest(browser_hash, hash_token(cookie)))


def usable_link(db: Session, token: str) -> LoginLink | None:
    if not TOKEN.match(token or ""):
        return None
    return db.scalars(select(LoginLink).where(LoginLink.token_hash == hash_token(token), LoginLink.used_at.is_(None),
                                              LoginLink.expires_at > func.now())).first()


@router.get("/sign-in", response_class=HTMLResponse)
def sign_in_page(request: Request, token: str = "", db: Session = Depends(get_db)):
    """Looking at the link doesn't use it up: only pressing the button does."""
    link = usable_link(db, token)
    if not link:
        return expired_page()
    say = "Press the button to finish signing in."
    name = SIGN_IN_PROVIDERS.get(link.provider or "")
    if name and same_browser(request, link.browser_hash):
        say += f" After this, Continue with {name} signs you straight in."
    elif name:
        say += (f" To sign in with {name} in future as well, open this link in the browser where you chose "
                f"Continue with {name} instead.")
    form = (f'<p>{html.escape(say)}</p><form method="post" action="/api/auth/sign-in">'
            f'<input type="hidden" name="token" value="{html.escape(token, quote=True)}">'
            f'<button type="submit">Sign in</button></form>')
    return page("Sign in to Richard’s Health", form)


@router.post("/sign-in")
def sign_in(request: Request, background: BackgroundTasks, token: str = Form(""), db: Session = Depends(get_db)):
    if not same_origin(request):
        return page("Please try again", "<p>Please open the link from your email again.</p>" + HOME, status=403)
    if not TOKEN.match(token or ""):
        return expired_page()
    # use the link up in one step, so the same link can't sign in twice
    used = db.execute(update(LoginLink)
                      .where(LoginLink.token_hash == hash_token(token), LoginLink.used_at.is_(None),
                             LoginLink.expires_at > func.now())
                      .values(used_at=func.now())
                      .returning(LoginLink.email, LoginLink.next_path, LoginLink.provider, LoginLink.subject,
                                 LoginLink.browser_hash)).first()
    if not used:
        db.commit()
        return expired_page()
    email, next_path, provider, subject, browser_hash = used
    new = db.execute(insert(User).values(email=email).on_conflict_do_nothing(index_elements=["email"])
                     .returning(User.id)).first()
    user = db.scalars(select(User).where(User.email == email)).one()
    if user.banned_at:
        db.commit()
        background.add_task(alerts.suspended_tried, user.id, email)
        return page("You can’t sign in", "<p>This account has been suspended.</p>" + HOME, status=403)
    if provider and subject and same_browser(request, browser_hash):
        # the address is confirmed, in the browser that signed in with the provider: join that account to this user
        db.execute(insert(ProviderAccount).values(user_id=user.id, provider=provider, subject=subject, email=email)
                   .on_conflict_do_nothing(index_elements=["provider", "subject"]))
    response = RedirectResponse(safe_next(next_path) or DEFAULT_NEXT, status_code=303)
    start_session(db, user, response)
    db.commit()
    if new:
        name = SIGN_IN_PROVIDERS.get(provider or "")
        background.add_task(alerts.signed_up, user.id, email,
                            f"with {name}, confirming the address by email link" if name else "by email link")
    if provider:
        response.delete_cookie(LINK_COOKIE, path="/api/auth", httponly=True, secure=settings().cookie_secure,
                               samesite="lax")
    return response


@router.post("/sign-out", dependencies=[Depends(require_site_request)])
def sign_out(s: UserSession | None = Depends(current_session), db: Session = Depends(get_db)):
    if s:
        db.delete(s)
        db.commit()
    response = JSONResponse({"ok": True})
    end_session(response)
    return response
