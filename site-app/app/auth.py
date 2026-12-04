"""Signing in with an email link (plan phase 2).

1. The site's page sends an email address to POST /api/auth/email-link.
2. The app emails a one-time link to /api/auth/sign-in?token=..., valid for 15 minutes.
3. Opening the link shows a "Sign in" button. Pressing it (a POST) uses up the link and signs the person in.
   The button is there because some email systems open links to scan them, which would otherwise use them up.
4. The first sign-in with an address makes the account. Signed in lasts 30 days.
"""
import html
import ipaddress
import logging
import re
from datetime import timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import mail
from .config import settings
from .db import get_db
from .deps import current_session, end_session, now, start_session
from .models import LoginLink, User, UserSession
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
    db.execute(delete(LoginLink).where(LoginLink.created_at < func.now() - KEEP_LINKS))
    db.execute(delete(UserSession).where(UserSession.expires_at < func.now() - timedelta(days=1)))


def sign_in_email(link: str) -> tuple[str, str, str]:
    subject = "Your sign-in link for Richard’s Health"
    text = (f"Hello,\n\nHere’s your link to sign in to Richard’s Health:\n\n{link}\n\n"
            "It works once, for the next 15 minutes. If you didn’t ask for it, you can ignore this email: "
            "nobody can sign in without the link.\n\nRichard’s Health\nhttps://richardshealth.ai\n")
    safe = html.escape(link, quote=True)
    body = (f'<p>Hello,</p><p>Here’s your link to sign in to Richard’s Health:</p>'
            f'<p><a href="{safe}" style="display:inline-block;padding:10px 18px;background:#2e3348;color:#ffffff;'
            f'text-decoration:none;border-radius:8px">Sign in</a></p>'
            f'<p>It works once, for the next 15 minutes. If you didn’t ask for it, you can ignore this email: '
            f'nobody can sign in without the link.</p><p>Richard’s Health<br>'
            f'<a href="https://richardshealth.ai">richardshealth.ai</a></p>')
    return subject, text, body


class LinkRequest(BaseModel):
    email: str
    next: str | None = None


@router.post("/email-link", status_code=202, dependencies=[Depends(require_site_request)])
def request_link(body: LinkRequest, request: Request, db: Session = Depends(get_db)):
    email = normalise_email(body.email)
    if not email:
        raise HTTPException(422, "Please enter a valid email address.")
    ip = valid_ip(client_ip(request))
    tidy_up(db)
    for what, window, most in LIMITS:
        if what == "ip" and not ip:
            continue
        column, value = (LoginLink.email, email) if what == "email" else (LoginLink.ip, ip)
        count = db.scalar(select(func.count()).select_from(LoginLink)
                          .where(column == value, LoginLink.created_at > func.now() - window))
        if count >= most:
            db.commit()
            return JSONResponse({"error": "You’ve asked for a lot of sign-in links. Please wait a while and try again."},
                                status_code=429, headers={"Retry-After": str(int(window.total_seconds()))})
    token = new_token()
    link = LoginLink(email=email, token_hash=hash_token(token), ip=ip, next_path=safe_next(body.next),
                     expires_at=now() + timedelta(minutes=LINK_MINUTES))
    db.add(link)
    db.commit()
    subject, text, html_body = sign_in_email(f"{settings().site_origin}/api/auth/sign-in?token={token}")
    try:
        mail.send(email, subject, text, html_body, tag="sign-in")
    except Exception as err:
        db.delete(link)
        db.commit()
        if isinstance(err, mail.MailNotConfigured):
            raise HTTPException(503, "Signing in isn’t switched on yet. Please try again later.")
        log.exception("sign-in email failed")
        raise HTTPException(502, "We couldn’t send the email just now. Please try again in a minute.")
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


def usable_link(db: Session, token: str) -> LoginLink | None:
    if not TOKEN.match(token or ""):
        return None
    return db.scalars(select(LoginLink).where(LoginLink.token_hash == hash_token(token), LoginLink.used_at.is_(None),
                                              LoginLink.expires_at > func.now())).first()


@router.get("/sign-in", response_class=HTMLResponse)
def sign_in_page(token: str = "", db: Session = Depends(get_db)):
    """Looking at the link doesn't use it up: only pressing the button does."""
    if not usable_link(db, token):
        return expired_page()
    form = (f'<p>Press the button to finish signing in.</p><form method="post" action="/api/auth/sign-in">'
            f'<input type="hidden" name="token" value="{html.escape(token, quote=True)}">'
            f'<button type="submit">Sign in</button></form>')
    return page("Sign in to Richard’s Health", form)


@router.post("/sign-in")
def sign_in(request: Request, token: str = Form(""), db: Session = Depends(get_db)):
    if not same_origin(request):
        return page("Please try again", "<p>Please open the link from your email again.</p>" + HOME, status=403)
    if not TOKEN.match(token or ""):
        return expired_page()
    # use the link up in one step, so the same link can't sign in twice
    used = db.execute(update(LoginLink)
                      .where(LoginLink.token_hash == hash_token(token), LoginLink.used_at.is_(None),
                             LoginLink.expires_at > func.now())
                      .values(used_at=func.now())
                      .returning(LoginLink.email, LoginLink.next_path)).first()
    if not used:
        db.commit()
        return expired_page()
    email, next_path = used
    db.execute(insert(User).values(email=email).on_conflict_do_nothing(index_elements=["email"]))
    user = db.scalars(select(User).where(User.email == email)).one()
    if user.banned_at:
        db.commit()
        return page("You can’t sign in", "<p>This account has been suspended.</p>" + HOME, status=403)
    response = RedirectResponse(safe_next(next_path) or DEFAULT_NEXT, status_code=303)
    start_session(db, user, response)
    db.commit()
    return response


@router.post("/sign-out", dependencies=[Depends(require_site_request)])
def sign_out(s: UserSession | None = Depends(current_session), db: Session = Depends(get_db)):
    if s:
        db.delete(s)
        db.commit()
    response = JSONResponse({"ok": True})
    end_session(response)
    return response
