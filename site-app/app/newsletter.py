"""The newsletter list (6 Dec 2026).

People join it three ways, each saying how often they want to hear (weekly, monthly or occasionally):
  - the pop-up on the site's pages (newsletter.js), which posts to POST /api/newsletter
  - signing up for an account: the "Choose a display name" step has a newsletter box, ticked to start with
  - their account page, which can also change how often, or leave
The /api/me side of the last two is in app/account.py, using subscribe() and unsubscribe() here.

Each new subscriber gets a welcome email, and Richard gets an email (ALERT_EMAIL, or ADMIN_EMAIL) for every sign-up
and every unsubscribe. Every email to a subscriber links to /api/newsletter/manage?token=..., which changes how often
or unsubscribes without signing in. Opening that link changes nothing (some email systems open links to scan them);
email apps' own one-click "Unsubscribe" posts to /api/newsletter/unsubscribe?token=... (RFC 8058).

Unsubscribing keeps the row, marked unsubscribed, so the admin can see who left. Deleting an account deletes its row,
and the admin can delete any row for good (someone asking to be forgotten). The IP address kept with a sign-up, for
the limit on sign-ups from one connection, is wiped after 30 days.

The admin's Newsletter section (/admin/newsletter) is in app/admin.py.
"""
import html
import logging
import re
from datetime import timedelta
from urllib.parse import urlsplit

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from . import alerts, mail
from .auth import HOME, normalise_email, page, safe_next, valid_ip
from .config import settings
from .db import engine, get_db
from .models import FREQUENCIES, Subscriber, User
from .security import client_ip, require_site_request

log = logging.getLogger("site_app.newsletter")
router = APIRouter(prefix="/api/newsletter")

NAMES = {"weekly": "Weekly", "monthly": "Monthly", "occasional": "Occasionally"}
SAYS = {"weekly": "about once a week", "monthly": "about once a month", "occasional": "only when there’s big news"}
SOURCES = {"popup": "the pop-up", "sign-up": "signing up for an account", "account": "their account page",
           "admin": "the admin"}
TOKEN = re.compile(r"^[a-f0-9]{64}$")
PER_CONNECTION = (timedelta(hours=1), 5)  # at most 5 sign-ups from one connection in an hour
KEEP_IPS = timedelta(days=30)


def subscribed_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Subscriber).where(Subscriber.unsubscribed_at.is_(None)))


def for_user(db: Session, user: User) -> Subscriber | None:
    """The account's own row: joined to it, or with its email address."""
    return db.scalars(select(Subscriber).where((Subscriber.user_id == user.id) | (Subscriber.email == user.email))
                      .order_by((Subscriber.user_id == user.id).desc())).first()


def subscribe(db: Session, email: str, frequency: str, source: str, page_path: str | None = None,
              user_id: int | None = None, ip: str | None = None) -> tuple[Subscriber, str]:
    """Adds the address, or brings it back, or changes how often. Returns the row and what happened: new, back,
    changed or same. Commits."""
    if frequency not in FREQUENCIES:
        raise HTTPException(422, "Please choose how often you’d like to hear.")
    sub = db.scalars(select(Subscriber).where(Subscriber.email == email)).first()
    if sub is None:
        sub = Subscriber(email=email, frequency=frequency, source=source, page=page_path, user_id=user_id, ip=ip)
        db.add(sub)
        what = "new"
    elif sub.unsubscribed_at:
        sub.unsubscribed_at, sub.subscribed_at, sub.frequency, sub.source = None, func.now(), frequency, source
        sub.page, sub.ip = page_path, ip or sub.ip
        what = "back"
    else:
        what = "same" if sub.frequency == frequency else "changed"
        sub.frequency = frequency
    if user_id and not sub.user_id:
        sub.user_id = user_id
    db.execute(update(Subscriber).where(Subscriber.ip.is_not(None), Subscriber.subscribed_at < func.now() - KEEP_IPS)
               .values(ip=None))
    db.commit()
    db.refresh(sub)
    return sub, what


def unsubscribe(db: Session, sub: Subscriber) -> bool:
    """True if they were on the list. Commits."""
    if sub.unsubscribed_at:
        return False
    sub.unsubscribed_at = func.now()
    db.commit()
    db.refresh(sub)
    return True


# ---- emails ----------------------------------------------------------------------------------------------------------

def manage_url(sub: Subscriber) -> str:
    return f"{settings().site_origin}/api/newsletter/manage?token={sub.unsubscribe_token}"


def unsubscribe_headers(sub: Subscriber) -> dict:
    """For every email to a subscriber: email apps show their own Unsubscribe button from these."""
    one_click = f"{settings().site_origin}/api/newsletter/unsubscribe?token={sub.unsubscribe_token}"
    return {"List-Unsubscribe": f"<{one_click}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}


def welcome_email(frequency: str, manage: str) -> tuple[str, str, str]:
    subject = "You’re on the Richard’s Health newsletter"
    text = (f"Hello,\n\nThanks for signing up. You’ll hear from me {SAYS[frequency]}: new readings from my Withings "
            f"Scale, Oura Ring and NHS record, what’s working and what isn’t.\n\nTo change how often, or to "
            f"unsubscribe, use this link at any time:\n{manage}\n\nRichard\nRichard’s Health\nhttps://richardshealth.ai\n")
    safe = html.escape(manage, quote=True)
    body = (f'<p>Hello,</p><p>Thanks for signing up. You’ll hear from me {html.escape(SAYS[frequency])}: new readings '
            f'from my Withings Scale, Oura Ring and NHS record, what’s working and what isn’t.</p>'
            f'<p><a href="https://richardshealth.ai" style="display:inline-block;padding:10px 18px;background:#1f2e45;'
            f'color:#ffffff;text-decoration:none;border-radius:8px">See the latest figures</a></p>'
            f'<p style="color:#586980;font-size:14px">To change how often, or to unsubscribe, '
            f'<a href="{safe}" style="color:#3577b8">use this link</a> at any time.</p>'
            f'<p>Richard<br>Richard’s Health<br><a href="https://richardshealth.ai">richardshealth.ai</a></p>')
    return subject, text, body


def admin_link(sub_id: int) -> str:
    return f"{settings().site_origin}/admin/newsletter?subscriber={sub_id}"


def welcome(sub_id: int) -> None:
    """Runs after the person has had their answer. Never raises."""
    try:
        with Session(engine()) as db:
            sub = db.get(Subscriber, sub_id)
            if not sub or sub.unsubscribed_at:
                return
            subject, text, body = welcome_email(sub.frequency, manage_url(sub))
            mail.send(sub.email, subject, text, body, tag="newsletter-welcome", headers=unsubscribe_headers(sub))
    except Exception:
        log.exception("newsletter welcome email failed for %s", sub_id)
        alerts.failure("a newsletter welcome email didn’t send",
                       f"Something went wrong sending it, for subscriber {sub_id}. They are on the list anyway.",
                       kind="newsletter-welcome")


def tell_richard(sub_id: int, what: str) -> None:
    """An email to Richard for each sign-up (new or back) and each unsubscribe. Never raises."""
    try:
        with Session(engine()) as db:
            sub = db.get(Subscriber, sub_id)
            if not sub:
                return
            total = subscribed_count(db)
            on_list = f"{total} {'person is' if total == 1 else 'people are'} on the list now."
            if what == "gone":
                subject = f"Newsletter unsubscribe: {sub.email}"
                body = f"{sub.email} unsubscribed from the newsletter. {on_list}"
            else:
                where = SOURCES.get(sub.source, sub.source) + (f" on {sub.page}" if sub.page and sub.source == "popup" else "")
                again = " again" if what == "back" else ""
                subject = f"New newsletter subscriber: {sub.email} ({NAMES[sub.frequency]})"
                body = (f"{sub.email} signed up{again} to the newsletter from {where}. They’d like to hear "
                        f"{SAYS[sub.frequency]}. {on_list}")
        alerts.activity(subject, f"{body}\n\nIn the admin: {admin_link(sub_id)}\n")
    except Exception:
        log.exception("newsletter alert failed for %s", sub_id)


def after_change(background: BackgroundTasks, sub: Subscriber, what: str) -> None:
    """The emails that follow subscribe() or unsubscribe()."""
    if what in ("new", "back"):
        background.add_task(welcome, sub.id)
        background.add_task(tell_richard, sub.id, what)
    elif what == "gone":
        background.add_task(tell_richard, sub.id, "gone")


# ---- the pop-up --------------------------------------------------------------------------------------------------

class SignUp(BaseModel):
    email: str = Field(max_length=320)
    frequency: str = "monthly"
    page: str | None = Field(None, max_length=2000)
    website: str | None = Field(None, max_length=500)  # a box people never see: bots fill it in


@router.post("", dependencies=[Depends(require_site_request)])
def sign_up(body: SignUp, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    thanks = {"ok": True, "frequency": body.frequency,
              "message": "You’re on the list. A welcome email is on its way."}
    if body.website:
        return thanks  # a bot: tell it nothing
    email = normalise_email(body.email)
    if not email:
        raise HTTPException(422, "Please enter a valid email address.")
    ip = valid_ip(client_ip(request))
    window, most = PER_CONNECTION
    if ip and db.scalar(select(func.count()).select_from(Subscriber).where(
            Subscriber.ip == ip, Subscriber.subscribed_at > func.now() - window)) >= most:
        return JSONResponse({"error": "That’s a lot of sign-ups from one place. Please try again later."},
                            status_code=429, headers={"Retry-After": str(int(window.total_seconds()))})
    try:
        path = safe_next(urlsplit((body.page or "").strip()).path or None)
    except ValueError:
        path = None
    sub, what = subscribe(db, email, body.frequency, "popup", path, ip=ip)
    after_change(background, sub, what)
    if what in ("same", "changed"):
        thanks["message"] = f"You’re already on the list. You’ll hear from me {SAYS[sub.frequency]}."
    return thanks


# ---- the link in every email: how often, or unsubscribe ----------------------------------------------------------

STYLE = """<style>
  fieldset { border: 0; padding: 0; margin: 0 0 1.25rem; }
  legend { font-weight: 600; margin-bottom: .5rem; }
  .opt { display: flex; gap: .6rem; align-items: baseline; padding: .55rem .75rem; margin-bottom: .4rem;
         border: 1px solid color-mix(in srgb, var(--fg) 18%, transparent); border-radius: 8px; cursor: pointer; }
  .opt:has(input:checked) { border-color: var(--fg); }
  .opt span { color: var(--muted); font-size: .9em; }
  .quiet { background: none; color: var(--fg); padding: .65rem 0; text-decoration: underline; font-weight: 400; }
  form + form { margin-top: 1.5rem; }
</style>"""

BROKEN = ("<p>It may have been copied wrongly. If you’re signed in on the site, your account page can change your "
          "newsletter settings.</p>" + HOME)


def by_token(db: Session, token: str) -> Subscriber | None:
    if not TOKEN.match(token or ""):
        return None
    return db.scalars(select(Subscriber).where(Subscriber.unsubscribe_token == token)).first()


def hidden(token: str) -> str:
    return f'<input type="hidden" name="token" value="{html.escape(token, quote=True)}">'


def manage_page(sub: Subscriber, token: str, said: str | None = None):
    if sub.unsubscribed_at:
        return page("You’re unsubscribed", (f"<p>{said}</p>" if said else "") +
                    f"<p>{html.escape(sub.email)} won’t get the newsletter. Changed your mind?</p>"
                    f'<form method="post" action="/api/newsletter/resubscribe">{hidden(token)}'
                    '<button type="submit">Subscribe again</button></form><p></p>' + HOME)
    options = "".join(
        f'<label class="opt"><input type="radio" name="frequency" value="{f}"{" checked" if f == sub.frequency else ""}>'
        f'<b>{NAMES[f]}</b> <span>{SAYS[f]}</span></label>' for f in FREQUENCIES)
    body = (STYLE + (f'<p role="status">{said}</p>' if said else "") +
            f"<p>{html.escape(sub.email)} is on the Richard’s Health newsletter.</p>"
            f'<form method="post" action="/api/newsletter/manage">{hidden(token)}'
            f'<fieldset><legend>How often would you like to hear?</legend>{options}</fieldset>'
            '<button type="submit">Save</button></form>'
            f'<form method="post" action="/api/newsletter/unsubscribe">{hidden(token)}'
            '<button type="submit" class="quiet">Unsubscribe from the newsletter</button></form>')
    return page("Your newsletter settings", body)


@router.get("/manage")
def manage(token: str = "", db: Session = Depends(get_db)):
    sub = by_token(db, token)
    if not sub:
        return page("This link doesn’t work", BROKEN, status=404)
    return manage_page(sub, token)


@router.post("/manage")
def change_frequency(token: str = Form(""), frequency: str = Form(""), db: Session = Depends(get_db)):
    sub = by_token(db, token)
    if not sub:
        return page("This link doesn’t work", BROKEN, status=404)
    if sub.unsubscribed_at:
        return manage_page(sub, token)
    if frequency in FREQUENCIES and frequency != sub.frequency:
        sub.frequency = frequency
        db.commit()
    return manage_page(sub, token, f"Saved. You’ll hear from me {SAYS[sub.frequency]}.")


@router.post("/unsubscribe")
def unsubscribe_link(request: Request, background: BackgroundTasks, token: str = Form(""),
                     db: Session = Depends(get_db)):
    """The button above, and email apps' one-click unsubscribe, which posts to the link itself (token in the address)
    from their own servers. It only ever takes someone off the list, so it needs no other checks."""
    token = token or request.query_params.get("token", "")
    sub = by_token(db, token)
    if not sub:
        return page("This link doesn’t work", BROKEN, status=404)
    if unsubscribe(db, sub):
        after_change(background, sub, "gone")
    return manage_page(sub, token, "Done. You won’t get any more newsletters.")


@router.post("/resubscribe")
def resubscribe_link(background: BackgroundTasks, token: str = Form(""), db: Session = Depends(get_db)):
    sub = by_token(db, token)
    if not sub:
        return page("This link doesn’t work", BROKEN, status=404)
    if sub.unsubscribed_at:
        sub, what = subscribe(db, sub.email, sub.frequency, sub.source, sub.page, sub.user_id)
        background.add_task(tell_richard, sub.id, what)
    return manage_page(sub, token, "Welcome back. You’re on the list again.")


@router.get("/unsubscribe")
def unsubscribe_get(token: str = ""):
    """Someone opening the one-click address in a browser: show the settings page, which changes nothing."""
    return RedirectResponse(f"/api/newsletter/manage?token={token if TOKEN.match(token or '') else ''}", status_code=303)
