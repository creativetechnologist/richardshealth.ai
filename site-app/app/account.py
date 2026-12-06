"""The signed-in person's own account: /api/me (plan phase 2)."""
import re
import unicodedata

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import delete, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import alerts, guard, newsletter
from .db import get_db
from .deps import current_session, current_user, end_session, is_admin_session, require_user
from .models import LoginLink, Post, Subscriber, Topic, User, UserSession
from .security import require_site_request

router = APIRouter(prefix="/api/me")

NAME_CHARS = re.compile(r"^[\w .'’-]+$")
# names that could pass for Richard or for someone running the site (compared without spaces or punctuation)
RESERVED = {"richard", "richardsmith", "richardshealth", "admin", "administrator", "moderator", "mod", "staff",
            "support", "system", "official"}


def account(user: User, s: UserSession | None, db: Session) -> dict:
    sub = newsletter.for_user(db, user)
    on = bool(sub and not sub.unsubscribed_at)
    return {"signed_in": True, "email": user.email, "display_name": user.display_name,
            "needs_display_name": user.display_name is None, "reply_emails": user.reply_emails,
            "newsletter": on, "newsletter_frequency": sub.frequency if sub else None,
            "admin": is_admin_session(s, user)}  # signed in to the site admin as well


def clean_display_name(value: str, user: User) -> str:
    name = " ".join(unicodedata.normalize("NFC", value or "").split())
    if not 2 <= len(name) <= 40:
        raise HTTPException(422, "Names need between 2 and 40 characters.")
    if not NAME_CHARS.match(name) or not any(c.isalpha() for c in name):
        raise HTTPException(422, "Names can use letters, numbers, spaces and . ' - _ only.")
    if not user.is_admin and re.sub(r"[\W_]", "", name.lower()) in RESERVED:
        raise HTTPException(422, "Please choose a different name.")
    try:
        blocked = guard.matches(name)
    except guard.GuardNotConfigured:
        alerts.failure("display names aren’t switched on", f"{user.email} tried to choose a display name, but "
                       "PUBLISH_EXCLUSIONS isn’t set on the site-app service, so nobody can.", kind="no-exclusions")
        raise HTTPException(503, "This isn’t switched on yet. Please try again later.")
    if blocked:
        # display names are refused rather than held: a name can't sensibly wait for approval
        raise HTTPException(422, "Please choose a different name.")
    return name


@router.get("")
def me(s: UserSession | None = Depends(current_session), user: User | None = Depends(current_user),
       db: Session = Depends(get_db)):
    return account(user, s, db) if user else {"signed_in": False}


class Changes(BaseModel):
    display_name: str | None = None
    reply_emails: bool | None = None
    newsletter: bool | None = None            # join or leave the newsletter (app/newsletter.py)
    newsletter_frequency: str | None = None   # weekly, monthly or occasional
    newsletter_source: str = "account"        # "sign-up" from the Choose a display name step


@router.patch("", dependencies=[Depends(require_site_request)])
def change(body: Changes, background: BackgroundTasks, s: UserSession | None = Depends(current_session),
           user: User = Depends(require_user), db: Session = Depends(get_db)):
    old_name, old_emails = user.display_name, user.reply_emails
    if body.display_name is not None:
        name = clean_display_name(body.display_name, user)
        taken = db.scalar(select(func.count()).select_from(User)
                          .where(func.lower(User.display_name) == name.lower(), User.id != user.id))
        if taken:
            raise HTTPException(409, "That name is taken. Please choose another.")
        user.display_name = name
    if body.reply_emails is not None:
        user.reply_emails = body.reply_emails
    try:
        db.commit()
    except IntegrityError:  # someone took the name a moment ago
        db.rollback()
        raise HTTPException(409, "That name is taken. Please choose another.")
    if user.display_name != old_name:
        background.add_task(alerts.named, user.id, user.email, old_name, user.display_name)
    if user.reply_emails != old_emails:
        background.add_task(alerts.reply_emails_set, user.id, user.display_name, user.email, user.reply_emails)
    change_newsletter(db, background, user, body)
    return account(user, s, db)


def change_newsletter(db: Session, background: BackgroundTasks, user: User, body: Changes) -> None:
    sub = newsletter.for_user(db, user)
    on = bool(sub and not sub.unsubscribed_at)
    if body.newsletter is False:
        if on and newsletter.unsubscribe(db, sub):
            newsletter.after_change(background, sub, "gone")
        return
    if body.newsletter or (on and body.newsletter_frequency):
        frequency = body.newsletter_frequency or (sub.frequency if sub else "monthly")
        source = body.newsletter_source if body.newsletter_source in ("sign-up", "account") else "account"
        sub, what = newsletter.subscribe(db, user.email, frequency, source, user_id=user.id)
        newsletter.after_change(background, sub, what)


class Deletion(BaseModel):
    confirm: bool = False


@router.delete("", dependencies=[Depends(require_site_request)])
def delete_account(body: Deletion, background: BackgroundTasks, user: User = Depends(require_user),
                   db: Session = Depends(get_db)):
    """Deletes the account, its comments, likes and sign-ins, the sign-in links sent to its address, and its address
    on the newsletter list."""
    if not body.confirm:
        raise HTTPException(422, "Please confirm that you want to delete your account.")
    name, email = user.display_name, user.email
    posts = db.scalar(select(func.count()).select_from(Post).where(Post.user_id == user.id, Post.deleted_at.is_(None)))
    db.execute(delete(LoginLink).where(LoginLink.email == user.email))
    db.execute(delete(Subscriber).where(Subscriber.email == user.email))
    db.delete(user)
    db.flush()
    # topics left with no posts at all (everyone in them has gone) go too
    db.execute(delete(Topic).where(~exists().where(Post.topic_id == Topic.id)))
    db.commit()
    background.add_task(alerts.account_deleted, name, email, posts)
    response = JSONResponse({"ok": True, "message": "Your account and your forum posts have been deleted."},
                            background=background)
    end_session(response)
    return response
