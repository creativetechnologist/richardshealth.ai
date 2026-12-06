"""Reply emails (plan phase 3), the one-click link that turns them off, and alerts to Richard (phase 5).

When a reply goes live, the topic's author and anyone it quotes get an email, if they have reply emails on.
One email per person per topic per half hour, however busy the topic. Held posts never send reply emails.

Alerts go to ALERT_EMAIL (or ADMIN_EMAIL) for each new topic, reply, report and held post, with a link straight to it
in the admin. An alert about a held post never includes its words or its topic's title, and a report's reason is
left out if it matches the publishing exclusion list. Richard's own posts don't send him alerts.
"""
import logging
import re

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from . import alerts, guard, mail
from .auth import HOME, page
from .config import settings
from .db import engine, get_db
from .models import Board, Post, Report, Topic, User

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
        alerts.failure("reply emails didn’t send", f"Something went wrong sending them, for post {post_id}.",
                       kind="reply-email")


def short(words: str, length: int = 600) -> str:
    return words if len(words) <= length else words[:length].rstrip() + "…"


def admin_link(post_id: int) -> str:
    return f"{settings().site_origin}/admin/comments?post={post_id}"


def post_alert(post_id: int, edited: bool = False) -> None:
    """After a new topic or reply is saved, or an edit leaves a post waiting for approval."""
    s = settings()
    if not s.alert_email:
        return
    try:
        with Session(engine()) as db:
            post = db.get(Post, post_id)
            topic = db.get(Topic, post.topic_id) if post else None
            if not post or post.deleted_at or post.status == "hidden" or topic.status == "hidden":
                return
            author = db.get(User, post.user_id)
            if s.admin_email and author.email == s.admin_email:
                return
            board = db.get(Board, topic.board_id)
            first = db.scalar(select(func.min(Post.id)).where(Post.topic_id == topic.id)) == post.id
            what = "edited a post" if edited else ("started a topic" if first else "replied")
            if post.status == "held" or (first and topic.status == "held"):
                subject = "A post is waiting for approval"
                body = (f"{author.display_name} {what} in {board.name} on Richard’s Health. It matches the publishing "
                        f"exclusion list, so it’s waiting for your approval and nobody else can see it. Its words "
                        f"aren’t in this email.\n\nReview it: {admin_link(post.id)}\n")
            elif edited:
                return
            else:
                subject = f"{'New topic' if first else 'New reply'}: {topic.title}"
                body = (f"{author.display_name} {what} in {board.name}: “{topic.title}”\n\n{short(post.body)}\n\n"
                        f"See it on the site: {s.site_origin}/comments/{board.slug}/{topic.slug}#post-{post.id}\n"
                        f"In the admin: {admin_link(post.id)}\n")
            mail.send(s.alert_email, subject, body, tag="alert")
    except Exception:
        log.exception("alert failed for post %s", post_id)
        alerts.failure("a new-post alert didn’t send", f"Something went wrong sending it, for post {post_id}.",
                       kind="post-alert")


def report_alert(report_id: int) -> None:
    """After someone reports a post."""
    s = settings()
    if not s.alert_email:
        return
    try:
        with Session(engine()) as db:
            report = db.get(Report, report_id)
            post = db.get(Post, report.post_id) if report else None
            if not post:
                return
            topic = db.get(Topic, post.topic_id)
            board = db.get(Board, topic.board_id)
            author = db.get(User, post.user_id)
            reporter = db.get(User, report.reporter_id) if report.reporter_id else None
            who = (reporter.display_name or "Someone") if reporter else "Someone who isn’t signed in"
            try:
                reason = None if guard.matches(report.reason) else report.reason
            except guard.GuardNotConfigured:
                reason = None
            live = post.status == "live" and topic.status == "live" and not post.deleted_at
            where = f"in “{topic.title}” ({board.name})" if live else f"in {board.name}"
            body = (f"{who} reported a post by {author.display_name} {where}.\n\n"
                    + (f"Their reason: {short(reason, 1000)}\n\n" if reason else
                       "Their reason matches the publishing exclusion list, so it isn’t in this email.\n\n")
                    + (f"The post: {short(post.body)}\n\n" if live else "")
                    + f"Deal with it: {admin_link(post.id)}\n")
            mail.send(s.alert_email, "A post has been reported", body, tag="alert")
    except Exception:
        log.exception("alert failed for report %s", report_id)
        alerts.failure("a report alert didn’t send", f"Something went wrong sending it, for report {report_id}.",
                       kind="report-alert")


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
