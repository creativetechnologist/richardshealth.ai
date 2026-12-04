"""Reply emails (plan phase 3), and the one-click link that turns them off.

When a reply goes live, the topic's author and anyone it quotes get an email, if they have reply emails on.
One email per person per topic per half hour, however busy the topic. Held posts never send emails.
"""
import logging
import re

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from . import mail
from .auth import HOME, page
from .config import settings
from .db import engine, get_db
from .models import Board, Post, Topic, User

log = logging.getLogger("site_app.notify")
router = APIRouter(prefix="/api/reply-emails")

QUIET_MINUTES = 30
TOKEN = re.compile(r"^[a-f0-9]{64}$")


def reply_email(name: str, title: str, words: str, url: str, off_url: str) -> tuple[str, str]:
    short = words if len(words) <= 600 else words[:600].rstrip() + "…"
    subject = f"New reply: {title}"
    body = (f"{name} replied in “{title}” on Richard’s Health:\n\n{short}\n\nRead it and reply: {url}\n\n"
            f"You get these emails when someone replies to a topic you started or quotes you. "
            f"To turn them off: {off_url}\n")
    return subject, body


def reply_posted(post_id: int) -> None:
    """Runs after the reply has been saved and the page has had its answer."""
    try:
        with Session(engine()) as db:
            post = db.get(Post, post_id)
            topic = db.get(Topic, post.topic_id) if post else None
            if not post or post.status != "live" or post.deleted_at or topic.status != "live":
                return
            board = db.get(Board, topic.board_id)
            replier = db.get(User, post.user_id)
            people = {topic.user_id}
            if post.quoted_post_id:
                quoted = db.get(Post, post.quoted_post_id)
                people.add(quoted.user_id if quoted else None)
            people -= {None, post.user_id}
            origin = settings().site_origin
            url = f"{origin}/comments/{board.slug}/{topic.slug}#post-{post.id}"
            for uid in sorted(people):
                person = db.get(User, uid)
                if not person or not person.reply_emails or person.banned_at:
                    continue
                # claim this person and topic for the next half hour; if someone else already has, skip
                claimed = db.execute(text(
                    "insert into reply_email_log (user_id, topic_id, sent_at) values (:u, :t, now()) "
                    "on conflict (user_id, topic_id) do update set sent_at = now() "
                    f"where reply_email_log.sent_at < now() - interval '{QUIET_MINUTES} minutes' returning user_id"),
                    {"u": uid, "t": topic.id}).first()
                db.commit()
                if not claimed:
                    continue
                off_url = f"{origin}/api/reply-emails/off?token={person.unsubscribe_token}"
                subject, body = reply_email(replier.display_name, topic.title, post.body, url, off_url)
                mail.send(person.email, subject, body, tag="reply", headers={
                    "List-Unsubscribe": f"<{off_url}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})
    except Exception:
        log.exception("reply email failed for post %s", post_id)


def person_for(db: Session, token: str) -> User | None:
    if not TOKEN.match(token or ""):
        return None
    return db.scalars(select(User).where(User.unsubscribe_token == token)).first()


@router.get("/off")
def off_page(token: str = "", db: Session = Depends(get_db)):
    """The link in the email shows a button, so a scanner opening the link doesn't change anything."""
    person = person_for(db, token)
    if not person:
        return page("This link doesn’t work", "<p>It may have been copied wrongly. You can turn reply emails off "
                                              "in your account on the site.</p>" + HOME, status=404)
    if not person.reply_emails:
        return page("Reply emails are off", "<p>You won’t get emails about replies. You can turn them back on in "
                                            "your account on the site.</p>" + HOME)
    form = ('<p>You’ll stop getting an email when someone replies to your topics or quotes you.</p>'
            f'<form method="post" action="/api/reply-emails/off"><input type="hidden" name="token" value="{token}">'
            '<button type="submit">Turn off reply emails</button></form>')
    return page("Turn off reply emails?", form)


@router.post("/off")
def turn_off(request: Request, token: str = Form(""), db: Session = Depends(get_db)):
    """The button above, and email apps' one-click unsubscribe (RFC 8058), which posts to the link itself (token in
    the address) from their own servers. It only ever turns emails off, so it doesn't need the checks other changes have."""
    person = person_for(db, token or request.query_params.get("token", ""))
    if not person:
        return page("This link doesn’t work", "<p>It may have been copied wrongly. You can turn reply emails off "
                                              "in your account on the site.</p>" + HOME, status=404)
    db.execute(update(User).where(User.id == person.id).values(reply_emails=False))
    db.commit()
    return page("Reply emails are off", "<p>You won’t get emails about replies any more. You can turn them back on "
                                        "in your account on the site.</p>" + HOME)
