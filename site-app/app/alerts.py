"""Activity and failure emails to Richard, at ALERT_EMAIL (or ADMIN_EMAIL), as well as those in app/notify.py.

Activity: each sign-up, display name, reply-email setting, like, edit, deletion and deleted account. Richard's own
actions don't send him emails. Nothing here ever includes the words of a held or deleted post.

Failures: anything that stops someone signing up, signing in or posting, and any unexpected error. Each kind of
failure sends at most one email every 10 minutes, so a burst of the same problem doesn't fill the inbox. Failure
emails never include the error's own text when it could hold someone's details: the site-app logs on Railway have it.

If Postmark itself is what's failing, these emails can't be sent either; the failure is still in the logs.
"""
import logging
import time

from . import mail
from .config import settings

log = logging.getLogger("site_app.alerts")

FAILURE_QUIET_SECONDS = 600
_last_failure: dict[str, float] = {}  # kind of failure -> when it last sent an email (per running app)


def short(words: str, length: int = 300) -> str:
    return words if len(words) <= length else words[:length].rstrip() + "…"


def activity(subject: str, body: str, actor_email: str | None = None) -> None:
    """An email about something someone did. Never raises: it runs after the person has had their answer."""
    s = settings()
    if not s.alert_email:
        return
    if actor_email and s.admin_email and actor_email.lower() == s.admin_email:
        return
    try:
        mail.send(s.alert_email, subject, body, tag="activity")
    except Exception:
        log.exception("activity email failed: %s", subject)


def failure(what: str, detail: str, kind: str | None = None) -> None:
    """An email about something that went wrong. Never raises."""
    s = settings()
    if not s.alert_email:
        return
    kind = kind or what
    now = time.monotonic()
    last = _last_failure.get(kind)
    if last is not None and now - last < FAILURE_QUIET_SECONDS:
        return
    _last_failure[kind] = now
    body = (f"{detail}\n\nMore detail is in the site-app logs on Railway. If the same thing goes wrong again in the "
            f"next {FAILURE_QUIET_SECONDS // 60} minutes, you won’t get another email about it.\n")
    try:
        mail.send(s.alert_email, f"Something went wrong: {what}", body, tag="failure")
    except Exception:
        log.exception("failure email failed: %s", what)


# ---- the emails themselves -----------------------------------------------------------------------------------------

def person_link(user_id: int | None = None) -> str:
    origin = settings().site_origin
    return f"{origin}/admin/users?user={user_id}" if user_id else f"{origin}/admin/users"


def post_links(board_slug: str, topic_slug: str, post_id: int) -> str:
    origin = settings().site_origin
    return (f"See it on the site: {origin}/comments/{board_slug}/{topic_slug}#post-{post_id}\n"
            f"In the admin: {origin}/admin/comments?post={post_id}\n")


def signed_up(user_id: int, email: str, how: str) -> None:
    activity(f"New sign-up: {email}",
             f"{email} made an account on Richard’s Health {how}. They haven’t chosen a display name yet.\n\n"
             f"In the admin: {person_link(user_id)}\n", email)


def suspended_tried(user_id: int, email: str) -> None:
    activity("A suspended account tried to sign in",
             f"{email}, whose account is suspended, tried to sign in. They couldn’t.\n\n"
             f"In the admin: {person_link(user_id)}\n", email)


def named(user_id: int, email: str, old: str | None, new: str) -> None:
    if old:
        subject, what = f"Display name changed: {new}", f"changed their display name from “{old}” to “{new}”"
    else:
        subject, what = f"Sign-up finished: {new}", f"chose the display name “{new}”, so they can now post"
    activity(subject, f"{email} {what}.\n\nIn the admin: {person_link(user_id)}\n", email)


def reply_emails_set(user_id: int, name: str | None, email: str, on: bool) -> None:
    state = "on" if on else "off"
    activity(f"Reply emails turned {state}: {name or email}",
             f"{name or 'Someone without a display name'} ({email}) turned reply emails {state}.\n\n"
             f"In the admin: {person_link(user_id)}\n", email)


def account_deleted(name: str | None, email: str, posts: int) -> None:
    activity(f"Account deleted: {name or email}",
             f"{name or 'Someone without a display name'} ({email}) deleted their account, and with it "
             f"{posts} post{'' if posts == 1 else 's'}, their likes and their sign-ins.\n", email)


def liked(liker: str, liker_email: str, author: str, title: str, words: str, board_slug: str, topic_slug: str,
          post_id: int, likes: int, on: bool) -> None:
    did = "liked" if on else "took back their like of"
    activity(f"{liker} {'liked' if on else 'unliked'} a post: {title}",
             f"{liker} {did} {author}’s post in “{title}”. It now has {likes} like{'' if likes == 1 else 's'}.\n\n"
             f"{short(words)}\n\n" + post_links(board_slug, topic_slug, post_id), liker_email)


def edited(who: str, who_email: str, what: str, title: str, words: str, board_slug: str, topic_slug: str,
           post_id: int) -> None:
    activity(f"Edited: {title}", f"{who} {what} in “{title}”. It now says:\n\n{short(words, 600)}\n\n"
             + post_links(board_slug, topic_slug, post_id), who_email)


def deleted(who: str, who_email: str, title: str, board_name: str, whole_topic: bool) -> None:
    what = f"deleted their topic “{title}”, which had no replies" if whole_topic else \
        f"deleted one of their posts in “{title}”"
    activity(f"Post deleted: {title}", f"{who} {what} ({board_name}). Its words are gone, so they aren’t in this "
             "email.\n", who_email)


def renamed(who: str, who_email: str, old: str, new: str, board_slug: str, topic_slug: str, post_id: int) -> None:
    activity(f"Topic renamed: {new}", f"{who} changed their topic’s title from “{old}” to “{new}”.\n\n"
             + post_links(board_slug, topic_slug, post_id), who_email)
