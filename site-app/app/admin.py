"""The site admin's data (plan phase 5): /api/admin/*, for the page at /admin.

Only for the admin: the account named in ADMIN_EMAIL, signed in with Google in the last 12 hours (see oauth.py).
Anyone else gets "Please sign in" and nothing more. Every change is written to the admin log.

Sections so far: Comments (posts and topics, held posts, reports), Users, Errors (errors.py), Visitors (visits.py),
Newsletter (newsletter.py), Redirects and short links (redirects.py), the Admin log and the
Audit trail (every change to every table, recorded by the database itself: migrations/versions/0008_audit_trail.py). Later sections
(docs/site-comments-plan.md, "Later admin sections") add their own routes here, behind the same check.

Held posts: they matched the publishing exclusion list. Approving one that still matches needs "confirm", because
the rule is that nothing about the medicines on that list is published: approve only a post that isn't about them
(the list caught a word used some other way), or edit the words first. Restoring a hidden post or editing a live one
checks the words again, so neither ever publishes a match on its own. Editing a held post leaves it held: only
"approve" makes it live.
"""
import csv
import io
from datetime import date, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import Text, and_, cast, delete, exists, func, or_, select, text, update
from sqlalchemy.orm import Session, aliased

from . import errors, guard, newsletter, redirects, visits
from .auth import normalise_email
from .config import settings
from .db import get_db
from .deps import current_session, is_admin_session, now
from .forum import clean_body, clean_title, iso, must_hold, topic_url
from .models import (FREQUENCIES, AdminLog, AuditEntry, Board, Like, Post, ProviderAccount, Redirect, RedirectUse,
                     Report, SiteError, Subscriber, Topic, User, UserSession, Visit)
from .security import require_site_request

PER_PAGE = 30
LOG_PER_PAGE = 50


def no_store(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/admin", dependencies=[Depends(no_store)])


def require_admin(s: UserSession | None = Depends(current_session), db: Session = Depends(get_db)) -> User:
    user = db.get(User, s.user_id) if s else None
    if not is_admin_session(s, user):
        raise HTTPException(401, "Please sign in with Google to use the admin.")
    return user


def require_admin_change(admin: User = Depends(require_admin), _=Depends(require_site_request)) -> User:
    """Changes also have to come from the site's own pages (see security.py)."""
    return admin


class Note(BaseModel):
    reason: str | None = None  # why, for the admin log
    confirm: bool = False      # approving words that still match the exclusion list


def reason_of(note: Note | None) -> str | None:
    text = " ".join(((note.reason if note else None) or "").split())
    if len(text) > 500:
        raise HTTPException(422, "Please keep the reason under 500 characters.")
    return text or None


def logged(db: Session, admin: User, action: str, target_type: str | None, target_id: int | None,
           reason: str | None = None, **details) -> None:
    db.add(AdminLog(admin_id=admin.id, action=action, target_type=target_type, target_id=target_id, reason=reason,
                    details=details or None))


def matches_list(text: str) -> bool | None:
    try:
        return guard.matches(text)
    except guard.GuardNotConfigured:
        return None


def held_match(p: Post, t: Topic, first: bool) -> bool | None:
    """Whether a held post's words (and an opening post's title) still match; None when the list isn't set."""
    found = [matches_list(p.body)] + ([matches_list(t.title)] if first else [])
    return None if None in found else any(found)


def first_id_of(db: Session, topic_id: int) -> int | None:
    return db.scalar(select(func.min(Post.id)).where(Post.topic_id == topic_id))


def resolve_reports(db: Session, admin: User, post_ids, outcome: str) -> int:
    done = db.execute(update(Report).where(Report.post_id.in_(post_ids), Report.resolved_at.is_(None))
                      .values(resolved_at=func.now(), resolved_by=admin.id, outcome=outcome))
    return done.rowcount or 0


def status_for(*held: bool) -> str:
    return "held" if any(held) else "live"


# ---- who's signed in, and what needs doing -------------------------------------------------------------------------

def held_condition():
    opening = aliased(Post)
    first = select(func.min(opening.id)).where(opening.topic_id == Post.topic_id).scalar_subquery()
    return or_(Post.status == "held", and_(Topic.status == "held", Post.id == first))


def reported_condition():
    return exists().where(Report.post_id == Post.id, Report.resolved_at.is_(None))


def hidden_condition():
    return or_(Post.status == "hidden", Topic.status == "hidden")


def counts(db: Session) -> dict:
    def posts_where(cond):
        return db.scalar(select(func.count()).select_from(Post).join(Topic, Topic.id == Post.topic_id).where(cond))
    return {"held": posts_where(held_condition()), "reported": posts_where(reported_condition()),
            "hidden": posts_where(hidden_condition()),
            "posts_today": posts_where(Post.created_at > func.now() - timedelta(days=1)),
            "users": db.scalar(select(func.count()).select_from(User)),
            "banned": db.scalar(select(func.count()).select_from(User).where(User.banned_at.is_not(None))),
            "errors": errors.open_count(db),
            "visits_today": visits.totals(db, 24)["visits"],
            "subscribers": newsletter.subscribed_count(db),
            "subscribers_week": db.scalar(select(func.count()).select_from(Subscriber).where(
                Subscriber.unsubscribed_at.is_(None), Subscriber.subscribed_at > func.now() - timedelta(days=7)))}


@router.get("/me")
def me(s: UserSession | None = Depends(current_session), admin: User = Depends(require_admin),
       db: Session = Depends(get_db)):
    return {"email": admin.email, "display_name": admin.display_name, "expires_at": iso(s.expires_at),
            "counts": counts(db)}


# ---- Comments: posts -----------------------------------------------------------------------------------------------

SHOWS = ("held", "reported", "recent", "hidden")


def post_rows_json(db: Session, rows) -> list[dict]:
    post_ids = [p.id for p, *_ in rows]
    topic_ids = {t.id for _, t, *_ in rows}
    firsts = dict(db.execute(select(Post.topic_id, func.min(Post.id)).where(Post.topic_id.in_(topic_ids))
                             .group_by(Post.topic_id)).all()) if topic_ids else {}
    likes = dict(db.execute(select(Like.post_id, func.count()).where(Like.post_id.in_(post_ids))
                            .group_by(Like.post_id)).all()) if post_ids else {}
    reports: dict[int, list] = {}
    if post_ids:
        reporter = aliased(User)
        for r, name in db.execute(select(Report, reporter.display_name).outerjoin(reporter, reporter.id == Report.reporter_id)
                                  .where(Report.post_id.in_(post_ids), Report.resolved_at.is_(None))
                                  .order_by(Report.created_at)):
            reports.setdefault(r.post_id, []).append({
                "id": r.id, "reason": r.reason, "created_at": iso(r.created_at),
                "reporter": name if r.reporter_id else None, "signed_in": r.reporter_id is not None})
    out = []
    for p, t, b, author in rows:
        first = firsts.get(t.id) == p.id
        held = p.status == "held" or (first and t.status == "held")
        out.append({
            "id": p.id, "body": p.body, "status": p.status, "held": held, "first": first,
            "deleted": p.deleted_at is not None, "created_at": iso(p.created_at), "edited_at": iso(p.edited_at),
            "likes": likes.get(p.id, 0), "reports": reports.get(p.id, []),
            # only worked out for held posts: whether the words (and an opening post's title) still match
            "matches_list": held_match(p, t, first) if held else None,
            "author": {"id": author.id, "display_name": author.display_name, "banned": author.banned_at is not None},
            "topic": {"id": t.id, "title": t.title, "status": t.status, "pinned": t.pinned, "locked": t.locked,
                      "url": topic_url(b.slug, t.slug)},
            "board": {"slug": b.slug, "name": b.name},
            "url": f"{topic_url(b.slug, t.slug)}#post-{p.id}"})
    return out


@router.get("/posts")
def posts(show: str = Query("held"), post: int | None = Query(None, ge=1), author: int | None = Query(None, ge=1),
          topic: int | None = Query(None, ge=1), page: int = Query(1, ge=1, le=1000),
          admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """One list of posts: held (oldest first), reported, recent or hidden; or one post, author or topic."""
    if show not in SHOWS:
        raise HTTPException(422, "Unknown list.")
    query = (select(Post, Topic, Board, User).join(Topic, Topic.id == Post.topic_id)
             .join(Board, Board.id == Topic.board_id).join(User, User.id == Post.user_id))
    if post:
        query = query.where(Post.id == post)
    elif author:
        query = query.where(Post.user_id == author).order_by(Post.created_at.desc(), Post.id.desc())
    elif topic:
        query = query.where(Post.topic_id == topic).order_by(Post.created_at, Post.id)
    elif show == "held":
        query = query.where(held_condition()).order_by(Post.created_at, Post.id)
    elif show == "reported":
        latest = select(func.max(Report.created_at)).where(Report.post_id == Post.id,
                                                           Report.resolved_at.is_(None)).scalar_subquery()
        query = query.where(reported_condition()).order_by(latest.desc(), Post.id.desc())
    elif show == "hidden":
        query = query.where(hidden_condition()).order_by(Post.created_at.desc(), Post.id.desc())
    else:
        query = query.order_by(Post.created_at.desc(), Post.id.desc())
    rows = db.execute(query.offset((page - 1) * PER_PAGE).limit(PER_PAGE + 1)).all()
    if post and not rows:
        raise HTTPException(404, "That post isn’t here. It may have been deleted.")
    return {"show": show, "page": page, "more": len(rows) > PER_PAGE, "counts": counts(db),
            "posts": post_rows_json(db, rows[:PER_PAGE])}


def post_and_topic(db: Session, post_id: int) -> tuple[Post, Topic, bool]:
    p = db.get(Post, post_id)
    if not p:
        raise HTTPException(404, "That post isn’t here. It may have been deleted.")
    t = db.get(Topic, p.topic_id)
    return p, t, first_id_of(db, t.id) == p.id


def one_post(db: Session, post_id: int) -> dict:
    row = db.execute(select(Post, Topic, Board, User).join(Topic, Topic.id == Post.topic_id)
                     .join(Board, Board.id == Topic.board_id).join(User, User.id == Post.user_id)
                     .where(Post.id == post_id)).first()
    return post_rows_json(db, [row])[0] if row else None


POST_ACTIONS = ("hide", "restore", "approve", "reject", "dismiss-reports")


@router.post("/posts/{post_id}/{action}")
def post_action(post_id: int, action: str, note: Note | None = None, admin: User = Depends(require_admin_change),
                db: Session = Depends(get_db)):
    if action not in POST_ACTIONS:
        raise HTTPException(404, "Unknown action.")
    p, t, first = post_and_topic(db, post_id)
    reason = reason_of(note)
    held = p.status == "held" or (first and t.status == "held")
    message = None
    if action == "hide":
        p.status = "hidden"
        if first:
            t.status = "hidden"  # an opening post takes its topic with it
        resolve_reports(db, admin, [p.id], "hidden")
        message = "Hidden. Nobody else can see it." + (" Its topic is hidden too." if first else "")
    elif action == "restore":
        if p.status != "hidden" and not (first and t.status == "hidden"):
            raise HTTPException(409, "That post isn’t hidden.")
        p.status = status_for(must_hold(p.body)) if p.status == "hidden" else p.status
        if first:
            t.status = status_for(must_hold(t.title), p.status == "held")
        held_now = p.status == "held" or (first and t.status == "held")
        message = ("It matches the publishing exclusion list, so it’s waiting for approval again." if held_now
                   else "Restored. Everyone can see it again.")
    elif action == "approve":
        if not held:
            raise HTTPException(409, "That post isn’t waiting for approval.")
        still = must_hold(p.body) or (first and must_hold(t.title))
        if still and not (note and note.confirm):
            raise HTTPException(409, "These words still match the publishing exclusion list. Approve only if the "
                                     "post isn’t about the medicines on that list, or edit it first.")
        p.status = "live"
        if first:
            t.status = "live"
        t.last_post_at = func.greatest(Topic.last_post_at, p.created_at)
        message = "Approved. Everyone can see it now."
    elif action == "reject":
        if not held:
            raise HTTPException(409, "That post isn’t waiting for approval.")
        p.status = "hidden"
        if first:
            t.status = "hidden"
        message = "Rejected. It stays hidden; its author can no longer see it either."
    else:  # dismiss-reports
        n = resolve_reports(db, admin, [p.id], "kept")
        if not n:
            raise HTTPException(409, "That post has no open reports.")
        message = "Reports dismissed. The post stays up."
    details = {"status": p.status, "topic_status": t.status if first else None}
    if action == "approve":
        details["matched_list"] = bool(still)
    logged(db, admin, f"post.{action.replace('-', '_')}", "post", p.id, reason,
           **{k: v for k, v in details.items() if v is not None})
    db.commit()
    return {"ok": True, "message": message, "post": one_post(db, p.id)}


class PostEdit(Note):
    body: str


@router.patch("/posts/{post_id}")
def edit_post(post_id: int, data: PostEdit, admin: User = Depends(require_admin_change), db: Session = Depends(get_db)):
    """Edits someone's words (to take out something that shouldn't be there). The new words are checked like any
    other post: if a live post's new words match the exclusion list, it is held. Held and hidden posts stay so."""
    p, t, first = post_and_topic(db, post_id)
    if p.deleted_at:
        raise HTTPException(409, "Its author deleted this post.")
    body = clean_body(data.body)
    matched = must_hold(body)
    was_held = p.status == "held" or (first and t.status == "held")
    p.body, p.edited_at = body, func.now()
    if p.status == "live":
        p.status = status_for(matched)
    if first and t.status == "live":
        t.status = status_for(must_hold(t.title), p.status == "held")
    logged(db, admin, "post.edit", "post", p.id, reason_of(data), status=p.status)
    db.commit()
    if was_held:
        message = "Saved. It’s still waiting for approval." + (
            " The new words still match the publishing exclusion list." if matched else "")
    elif p.status == "held" or (first and t.status == "held"):
        message = "Saved. The new words match the publishing exclusion list, so the post is held."
    else:
        message = "Saved."
    return {"ok": True, "post": one_post(db, p.id), "message": message}


@router.delete("/posts/{post_id}")
def delete_post(post_id: int, note: Note | None = None, admin: User = Depends(require_admin_change),
                db: Session = Depends(get_db)):
    p, t, first = post_and_topic(db, post_id)
    if first:
        raise HTTPException(409, "This is the topic’s opening post. Delete the whole topic instead, or hide it.")
    logged(db, admin, "post.delete", "post", p.id, reason_of(note), topic_id=t.id, author_id=p.user_id)
    db.delete(p)
    db.commit()
    return {"ok": True, "message": "Deleted for good."}


# ---- Comments: topics ----------------------------------------------------------------------------------------------

TOPIC_ACTIONS = ("pin", "unpin", "lock", "unlock", "hide", "restore")


def topic_json(t: Topic, b: Board) -> dict:
    return {"id": t.id, "title": t.title, "status": t.status, "pinned": t.pinned, "locked": t.locked,
            "url": topic_url(b.slug, t.slug), "board": {"slug": b.slug, "name": b.name}}


def topic_or_404(db: Session, topic_id: int) -> tuple[Topic, Board]:
    t = db.get(Topic, topic_id)
    if not t:
        raise HTTPException(404, "That topic isn’t here. It may have been deleted.")
    return t, db.get(Board, t.board_id)


@router.post("/topics/{topic_id}/{action}")
def topic_action(topic_id: int, action: str, note: Note | None = None, admin: User = Depends(require_admin_change),
                 db: Session = Depends(get_db)):
    if action not in TOPIC_ACTIONS:
        raise HTTPException(404, "Unknown action.")
    t, b = topic_or_404(db, topic_id)
    message = {"pin": "Pinned to the top of its board.", "unpin": "No longer pinned.",
               "lock": "Locked. Nobody can reply.", "unlock": "Unlocked. People can reply again."}.get(action)
    if action in ("pin", "unpin"):
        t.pinned = action == "pin"
    elif action in ("lock", "unlock"):
        t.locked = action == "lock"
    elif action == "hide":
        t.status = "hidden"
        ids = db.scalars(select(Post.id).where(Post.topic_id == t.id)).all()
        resolve_reports(db, admin, ids, "topic hidden")
        message = "Hidden. Nobody else can see the topic or its replies."
    else:  # restore
        if t.status != "hidden":
            raise HTTPException(409, "That topic isn’t hidden.")
        first = db.get(Post, first_id_of(db, t.id))
        t.status = status_for(must_hold(t.title), bool(first and first.status == "held"))
        message = ("Its title or opening post matches the publishing exclusion list, so it’s waiting for approval "
                   "again." if t.status == "held" else "Restored. Everyone can see it again.")
    logged(db, admin, f"topic.{action}", "topic", t.id, reason_of(note), status=t.status)
    db.commit()
    return {"ok": True, "message": message, "topic": topic_json(t, b)}


class TopicEdit(Note):
    title: str


@router.patch("/topics/{topic_id}")
def edit_topic(topic_id: int, data: TopicEdit, admin: User = Depends(require_admin_change),
               db: Session = Depends(get_db)):
    t, b = topic_or_404(db, topic_id)
    was = t.status
    t.title = clean_title(data.title)  # the address stays the same
    matched = must_hold(t.title)
    if t.status == "live":
        t.status = status_for(matched)
    logged(db, admin, "topic.edit", "topic", t.id, reason_of(data), status=t.status)
    db.commit()
    if was == "held":
        message = "Saved. It’s still waiting for approval: approve its opening post to put it up."
    elif t.status == "held":
        message = "Saved. The title matches the publishing exclusion list, so the topic is held."
    else:
        message = "Saved."
    return {"ok": True, "topic": topic_json(t, b), "message": message}


@router.delete("/topics/{topic_id}")
def delete_topic(topic_id: int, note: Note | None = None, admin: User = Depends(require_admin_change),
                 db: Session = Depends(get_db)):
    t, b = topic_or_404(db, topic_id)
    n = db.scalar(select(func.count()).select_from(Post).where(Post.topic_id == t.id))
    logged(db, admin, "topic.delete", "topic", t.id, reason_of(note), board=b.slug, posts=n, author_id=t.user_id)
    db.delete(t)
    db.commit()
    return {"ok": True, "message": f"Deleted for good, with its {n} post{'' if n == 1 else 's'}."}


# ---- Users ---------------------------------------------------------------------------------------------------------

def users_json(db: Session, users: list[User]) -> list[dict]:
    ids = [u.id for u in users]
    if not ids:
        return []
    by_status = {}
    for uid, status, n in db.execute(select(Post.user_id, Post.status, func.count()).where(Post.user_id.in_(ids))
                                     .group_by(Post.user_id, Post.status)):
        by_status.setdefault(uid, {})[status] = n
    providers = {}
    for uid, provider in db.execute(select(ProviderAccount.user_id, ProviderAccount.provider)
                                    .where(ProviderAccount.user_id.in_(ids))):
        providers.setdefault(uid, []).append(provider)
    return [{"id": u.id, "email": u.email, "display_name": u.display_name, "is_admin": u.is_admin,
             "created_at": iso(u.created_at), "last_seen_at": iso(u.last_seen_at),
             "banned_at": iso(u.banned_at), "ban_reason": u.ban_reason, "reply_emails": u.reply_emails,
             "posts": sum(by_status.get(u.id, {}).values()), "held": by_status.get(u.id, {}).get("held", 0),
             "hidden": by_status.get(u.id, {}).get("hidden", 0), "providers": sorted(providers.get(u.id, []))}
            for u in users]


@router.get("/users")
def users(q: str = Query("", max_length=100), show: str = Query("all"), user: int | None = Query(None, ge=1),
          page: int = Query(1, ge=1, le=1000), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = select(User)
    if user:
        query = query.where(User.id == user)
    words = q.strip()
    if words:
        like = "%" + words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(or_(User.email.ilike(like, escape="\\"), User.display_name.ilike(like, escape="\\")))
    if show == "banned":
        query = query.where(User.banned_at.is_not(None))
    rows = db.scalars(query.order_by(User.created_at.desc(), User.id.desc())
                      .offset((page - 1) * PER_PAGE).limit(PER_PAGE + 1)).all()
    return {"page": page, "more": len(rows) > PER_PAGE, "users": users_json(db, list(rows[:PER_PAGE]))}


class Ban(Note):
    hide_posts: bool = False


def user_or_404(db: Session, user_id: int) -> User:
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "That account isn’t here. It may have been deleted.")
    return u


@router.post("/users/{user_id}/ban")
def ban(user_id: int, data: Ban | None = None, admin: User = Depends(require_admin_change),
        db: Session = Depends(get_db)):
    data = data or Ban()
    u = user_or_404(db, user_id)
    if u.id == admin.id or u.is_admin:
        raise HTTPException(409, "You can’t ban the admin’s account.")
    if u.banned_at:
        raise HTTPException(409, "That account is already banned.")
    reason = reason_of(data)
    u.banned_at, u.ban_reason = now(), reason
    db.execute(delete(UserSession).where(UserSession.user_id == u.id))  # signed out everywhere
    hidden = 0
    if data.hide_posts:
        ids = db.scalars(select(Post.id).where(Post.user_id == u.id, Post.status != "hidden")).all()
        if ids:
            db.execute(update(Post).where(Post.id.in_(ids)).values(status="hidden"))
            resolve_reports(db, admin, ids, "hidden")
        hidden = len(ids)
    logged(db, admin, "user.ban", "user", u.id, reason, posts_hidden=hidden)
    db.commit()
    message = "Banned and signed out. They can’t sign in, post, like or report."
    if hidden:
        message += f" {hidden} of their posts {'is' if hidden == 1 else 'are'} hidden."
    return {"ok": True, "message": message, "user": users_json(db, [u])[0]}


@router.post("/users/{user_id}/unban")
def unban(user_id: int, note: Note | None = None, admin: User = Depends(require_admin_change),
          db: Session = Depends(get_db)):
    u = user_or_404(db, user_id)
    if not u.banned_at:
        raise HTTPException(409, "That account isn’t banned.")
    u.banned_at, u.ban_reason = None, None
    logged(db, admin, "user.unban", "user", u.id, reason_of(note))
    db.commit()
    return {"ok": True, "message": "Unbanned. Posts hidden when they were banned stay hidden; restore them one by "
                                   "one if you want them back.", "user": users_json(db, [u])[0]}


# ---- Errors --------------------------------------------------------------------------------------------------------

def error_json(e: SiteError) -> dict:
    return {"id": e.id, "kind": e.kind, "message": e.message, "location": e.location, "stack": e.stack,
            "page": e.page, "browser": e.browser, "count": e.count, "first_seen": iso(e.first_seen),
            "last_seen": iso(e.last_seen), "resolved_at": iso(e.resolved_at)}


@router.get("/errors")
def site_errors(show: str = Query("open"), error: int | None = Query(None, ge=1), page: int = Query(1, ge=1, le=1000),
                admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Open errors (newest last seen first), or those marked fixed, or one error."""
    if show not in ("open", "fixed"):
        raise HTTPException(422, "Unknown list.")
    query = select(SiteError)
    if error:
        query = query.where(SiteError.id == error)
    elif show == "open":
        query = query.where(SiteError.resolved_at.is_(None))
    else:
        query = query.where(SiteError.resolved_at.is_not(None))
    rows = db.scalars(query.order_by(SiteError.last_seen.desc(), SiteError.id.desc())
                      .offset((page - 1) * PER_PAGE).limit(PER_PAGE + 1)).all()
    if error and not rows:
        raise HTTPException(404, "That error isn’t here. It may have been deleted.")
    return {"show": show, "page": page, "more": len(rows) > PER_PAGE, "open": errors.open_count(db),
            "errors": [error_json(e) for e in rows[:PER_PAGE]]}


def error_or_404(db: Session, error_id: int) -> SiteError:
    e = db.get(SiteError, error_id)
    if not e:
        raise HTTPException(404, "That error isn’t here. It may have been deleted.")
    return e


@router.post("/errors/{error_id}/{action}")
def error_action(error_id: int, action: str, note: Note | None = None, admin: User = Depends(require_admin_change),
                 db: Session = Depends(get_db)):
    """fixed: off the open list until it happens again (then it comes back, with an email). reopen: back on it."""
    if action not in ("fixed", "reopen"):
        raise HTTPException(404, "Unknown action.")
    e = error_or_404(db, error_id)
    if action == "fixed":
        if e.resolved_at:
            raise HTTPException(409, "That error is already marked fixed.")
        e.resolved_at = now()
        message = "Marked fixed. If it happens again, it comes back to the open list and you’ll get an email."
    else:
        if not e.resolved_at:
            raise HTTPException(409, "That error is already open.")
        e.resolved_at = None
        message = "Back on the open list."
    logged(db, admin, f"error.{action}", "error", e.id, reason_of(note), message=errors.scrub(e.message, 120))
    db.commit()
    return {"ok": True, "message": message, "error": error_json(e), "open": errors.open_count(db)}


@router.delete("/errors/{error_id}")
def delete_error(error_id: int, note: Note | None = None, admin: User = Depends(require_admin_change),
                 db: Session = Depends(get_db)):
    e = error_or_404(db, error_id)
    logged(db, admin, "error.delete", "error", e.id, reason_of(note), message=errors.scrub(e.message, 120),
           count=e.count)
    db.delete(e)
    db.commit()
    return {"ok": True, "message": "Deleted. If it happens again, it starts a new entry.", "open": errors.open_count(db)}


# ---- Visitors ------------------------------------------------------------------------------------------------------

VISIT_PERIODS = (1, 24, 24 * 7, 24 * 30, 24 * 90)
VISITS_PER_PAGE = 50


def visit_json(v: Visit, name: str | None) -> dict:
    return {"id": v.id, "at": iso(v.at), "path": v.path, "query": v.query, "title": v.title, "referrer": v.referrer,
            "source": v.source, "medium": v.medium, "landing": v.landing, "session": v.session_id,
            "utm": {k: getattr(v, f"utm_{k}") for k in ("source", "medium", "campaign", "term", "content")
                    if getattr(v, f"utm_{k}")},
            "click_id": v.click_id, "ip": str(v.ip) if v.ip else None, "user_agent": v.user_agent,
            "browser": v.browser, "os": v.os, "device": v.device, "bot": v.is_bot, "country": v.country,
            "language": v.language, "timezone": v.timezone, "screen": v.screen, "viewport": v.viewport,
            "pixel_ratio": v.pixel_ratio, "connection": v.connection, "navigation": v.navigation,
            "user_id": v.user_id, "user": name}


@router.get("/visits")
def visitors(hours: int = Query(24), top: int = Query(10, ge=1, le=100), bots: bool = Query(False),
             source: str = Query("", max_length=255), page: int = Query(1, ge=1, le=1000),
             admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """The top sources of visits in the last so many hours, the most visited pages, devices and browsers, and the
    page views themselves, newest first (only from one source, if asked)."""
    if hours not in VISIT_PERIODS:
        raise HTTPException(422, "Unknown period.")
    since = now() - timedelta(hours=hours)
    query = (select(Visit, User.display_name).outerjoin(User, User.id == Visit.user_id).where(Visit.at >= since))
    if not bots:
        query = query.where(Visit.is_bot.is_(False))
    if source:
        query = query.where(Visit.source == source)
    rows = db.execute(query.order_by(Visit.id.desc()).offset((page - 1) * VISITS_PER_PAGE)
                      .limit(VISITS_PER_PAGE + 1)).all()
    return {"hours": hours, "top": top, "bots": bots, "source": source or None, "page": page,
            "more": len(rows) > VISITS_PER_PAGE, "totals": visits.totals(db, hours, bots),
            "sources": visits.top_sources(db, hours, top, bots), "campaigns": visits.top_campaigns(db, hours),
            "pages": visits.top_of(db, Visit.path, hours), "devices": visits.top_of(db, Visit.device, hours),
            "browsers": visits.top_of(db, Visit.browser, hours), "countries": visits.top_of(db, Visit.country, hours),
            "visits": [visit_json(v, name) for v, name in rows[:VISITS_PER_PAGE]]}


# ---- Newsletter ----------------------------------------------------------------------------------------------------

SUBSCRIBERS_PER_PAGE = 50
SUBSCRIBER_SHOWS = ("subscribed", "unsubscribed", "all")


def subscriber_json(sub: Subscriber, name: str | None) -> dict:
    return {"id": sub.id, "email": sub.email, "frequency": sub.frequency, "source": sub.source, "page": sub.page,
            "user_id": sub.user_id, "user": name, "created_at": iso(sub.created_at),
            "subscribed_at": iso(sub.subscribed_at), "unsubscribed_at": iso(sub.unsubscribed_at)}


def subscribers_query(show: str, frequency: str, q: str, subscriber: int | None):
    if show not in SUBSCRIBER_SHOWS:
        raise HTTPException(422, "Unknown list.")
    if frequency and frequency not in FREQUENCIES:
        raise HTTPException(422, "Unknown frequency.")
    query = select(Subscriber, User.display_name).outerjoin(User, User.id == Subscriber.user_id)
    if subscriber:
        return query.where(Subscriber.id == subscriber)
    if show == "subscribed":
        query = query.where(Subscriber.unsubscribed_at.is_(None))
    elif show == "unsubscribed":
        query = query.where(Subscriber.unsubscribed_at.is_not(None))
    if frequency:
        query = query.where(Subscriber.frequency == frequency)
    if q.strip():
        query = query.where(Subscriber.email.ilike(like_pattern(q.strip()), escape="\\"))
    return query


def newsletter_stats(db: Session) -> dict:
    on = Subscriber.unsubscribed_at.is_(None)
    since = lambda days: func.now() - timedelta(days=days)  # noqa: E731
    r = db.execute(select(
        func.count().filter(on), *(func.count().filter(on, Subscriber.frequency == f) for f in FREQUENCIES),
        func.count().filter(on, Subscriber.subscribed_at > since(7)),
        func.count().filter(on, Subscriber.subscribed_at > since(30)),
        func.count().filter(Subscriber.unsubscribed_at.is_not(None)),
        func.count().filter(Subscriber.unsubscribed_at > since(30)))).one()
    day = func.date_trunc("day", Subscriber.subscribed_at)
    days = db.execute(select(day, func.count()).where(Subscriber.subscribed_at > since(30)).group_by(day)
                      .order_by(day)).all()
    sources = db.execute(select(Subscriber.source, func.count()).where(on).group_by(Subscriber.source)
                         .order_by(func.count().desc())).all()
    pages = db.execute(select(Subscriber.page, func.count()).where(on, Subscriber.source == "popup")
                       .group_by(Subscriber.page).order_by(func.count().desc()).limit(10)).all()
    return {"subscribed": r[0], "frequencies": dict(zip(FREQUENCIES, r[1:4])), "week": r[4], "month": r[5],
            "unsubscribed": r[6], "unsubscribed_month": r[7],
            "days": [{"day": d.date().isoformat(), "count": n} for d, n in days],
            "sources": [{"name": k, "count": n} for k, n in sources],
            "pages": [{"name": k, "count": n} for k, n in pages]}


@router.get("/newsletter")
def subscribers(show: str = Query("subscribed"), frequency: str = Query("", max_length=10),
                q: str = Query("", max_length=100), subscriber: int | None = Query(None, ge=1),
                page: int = Query(1, ge=1, le=1000), admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    """The newsletter list, newest first, with the numbers at the top of the section."""
    query = subscribers_query(show, frequency, q, subscriber)
    rows = db.execute(query.order_by(Subscriber.subscribed_at.desc(), Subscriber.id.desc())
                      .offset((page - 1) * SUBSCRIBERS_PER_PAGE).limit(SUBSCRIBERS_PER_PAGE + 1)).all()
    if subscriber and not rows:
        raise HTTPException(404, "That subscriber isn’t here. They may have been deleted.")
    return {"page": page, "more": len(rows) > SUBSCRIBERS_PER_PAGE, "stats": newsletter_stats(db),
            "subscribers": [subscriber_json(sub, name) for sub, name in rows[:SUBSCRIBERS_PER_PAGE]]}


@router.get("/newsletter.csv")
def subscribers_csv(show: str = Query("subscribed"), frequency: str = Query("", max_length=10),
                    q: str = Query("", max_length=100), admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    """The list as a spreadsheet, with each person's own unsubscribe link, for sending a newsletter elsewhere."""
    rows = db.execute(subscribers_query(show, frequency, q, None).order_by(Subscriber.subscribed_at)).all()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["email", "frequency", "subscribed", "unsubscribed", "source", "page", "manage_link"])
    for sub, _ in rows:
        # a leading = + - @ would make a spreadsheet run the cell as a formula
        email = "'" + sub.email if sub.email[:1] in "=+-@" else sub.email
        w.writerow([email, sub.frequency, iso(sub.subscribed_at), iso(sub.unsubscribed_at) or "", sub.source,
                    sub.page or "", newsletter.manage_url(sub)])
    name = f"newsletter-{show}{'-' + frequency if frequency else ''}-{date.today().isoformat()}.csv"
    return Response(out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


class NewSubscriber(Note):
    email: str
    frequency: str = "monthly"


@router.post("/newsletter")
def add_subscriber(data: NewSubscriber, background: BackgroundTasks, admin: User = Depends(require_admin_change),
                   db: Session = Depends(get_db)):
    """Someone who asked to join some other way (by email, say). They get the welcome email."""
    email = normalise_email(data.email)
    if not email:
        raise HTTPException(422, "Please enter a valid email address.")
    reason = reason_of(data)
    sub, what = newsletter.subscribe(db, email, data.frequency, "admin")
    if what in ("same", "changed"):
        message = f"{email} was already on the list" + (", now " + newsletter.NAMES[sub.frequency].lower() if what == "changed" else "") + "."
    else:
        message = f"Added {email}. They’ll get the welcome email."
        background.add_task(newsletter.welcome, sub.id)
    logged(db, admin, "subscriber.add", "subscriber", sub.id, reason, frequency=sub.frequency)
    db.commit()
    return {"ok": True, "message": message}


def subscriber_or_404(db: Session, sub_id: int) -> Subscriber:
    sub = db.get(Subscriber, sub_id)
    if not sub:
        raise HTTPException(404, "That subscriber isn’t here. They may have been deleted.")
    return sub


@router.post("/newsletter/{sub_id}/unsubscribe")
def admin_unsubscribe(sub_id: int, note: Note | None = None, admin: User = Depends(require_admin_change),
                      db: Session = Depends(get_db)):
    sub = subscriber_or_404(db, sub_id)
    if sub.unsubscribed_at:
        raise HTTPException(409, "They’re already unsubscribed.")
    logged(db, admin, "subscriber.unsubscribe", "subscriber", sub.id, reason_of(note))
    newsletter.unsubscribe(db, sub)
    return {"ok": True, "message": f"Unsubscribed {sub.email}.",
            "subscriber": subscriber_json(sub, None)}


@router.delete("/newsletter/{sub_id}")
def delete_subscriber(sub_id: int, note: Note | None = None, admin: User = Depends(require_admin_change),
                      db: Session = Depends(get_db)):
    """For good: someone who asked to be forgotten. Signing up again starts a new row."""
    sub = subscriber_or_404(db, sub_id)
    logged(db, admin, "subscriber.delete", "subscriber", sub.id, reason_of(note))
    db.delete(sub)
    db.commit()
    return {"ok": True, "message": "Deleted for good."}


# ---- Redirects and short links (19 Dec 2026, redirects.py) --------------------------------------------------------

class RedirectIn(Note):
    from_path: str
    to_url: str
    permanent: bool | None = None  # left out: short links temporary, old addresses permanent
    utm_source: str | None = None
    utm_medium: str | None = None
    utm_campaign: str | None = None
    utm_content: str | None = None
    note: str | None = None  # what it's for, shown in the list


def redirect_json(r: Redirect, use: dict | None = None) -> dict:
    use = use or {}
    return {
        "id": r.id, "kind": "short" if r.from_path.startswith(redirects.SHORT) else "old",
        "from_path": r.from_path, "address": settings().site_origin + r.from_path, "to_url": r.to_url,
        "lands_on": redirects.landing_url(r), "permanent": r.permanent, "note": r.note,
        **{k: getattr(r, k) for k in redirects.TAGS},
        "created_at": iso(r.created_at), "updated_at": iso(r.updated_at),
        "uses": use.get("uses", 0), "uses_week": use.get("uses_week", 0), "bot_uses": use.get("bot_uses", 0),
        "last_used_at": iso(use.get("last_used_at")),
    }


def redirect_uses(db: Session, ids=None) -> dict[int, dict]:
    week = now().date() - timedelta(days=6)
    q = (select(RedirectUse.redirect_id, func.sum(RedirectUse.uses), func.sum(RedirectUse.uses).filter(
        RedirectUse.day >= week), func.sum(RedirectUse.bot_uses), func.max(RedirectUse.last_used_at).filter(
        RedirectUse.uses > 0)).group_by(RedirectUse.redirect_id))
    if ids is not None:
        q = q.where(RedirectUse.redirect_id.in_(ids))
    return {rid: {"uses": int(u or 0), "uses_week": int(w or 0), "bot_uses": int(b or 0), "last_used_at": last}
            for rid, u, w, b, last in db.execute(q)}


@router.get("/redirects")
def redirect_list(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(Redirect).order_by(Redirect.from_path)).all()
    uses = redirect_uses(db)
    out = [redirect_json(r, uses.get(r.id)) for r in rows]
    return {
        "short_links": [r for r in out if r["kind"] == "short"],
        "redirects": [r for r in out if r["kind"] == "old"],
        "uses_week": sum(r["uses_week"] for r in out),
        "short_base": settings().site_origin + redirects.SHORT,
        "options": {"sources": list(redirects.SOURCES), "mediums": redirects.MEDIUMS, "themes": list(redirects.THEMES)},
    }


def prepared(db: Session, data: RedirectIn, self_id: int | None = None) -> dict:
    try:
        return redirects.prepare(db, data, self_id)
    except redirects.Invalid as err:
        raise HTTPException(422, str(err))


def redirect_or_404(db: Session, redirect_id: int) -> Redirect:
    r = db.get(Redirect, redirect_id)
    if not r:
        raise HTTPException(404, "That redirect isn’t here. It may have been deleted.")
    return r


def what_it_is(r: Redirect) -> str:
    return "short link" if r.from_path.startswith(redirects.SHORT) else "redirect"


@router.post("/redirects")
def add_redirect(data: RedirectIn, admin: User = Depends(require_admin_change), db: Session = Depends(get_db)):
    reason = reason_of(data)
    r = Redirect(**prepared(db, data))
    db.add(r)
    db.flush()
    logged(db, admin, "redirect.add", "redirect", r.id, reason, address=r.from_path, to=r.to_url)
    db.commit()
    return {"ok": True, "message": f"Added the {what_it_is(r)} {r.from_path}.", "redirect": redirect_json(r)}


@router.patch("/redirects/{redirect_id}")
def edit_redirect(redirect_id: int, data: RedirectIn, admin: User = Depends(require_admin_change),
                  db: Session = Depends(get_db)):
    r = redirect_or_404(db, redirect_id)
    reason = reason_of(data)
    for k, v in prepared(db, data, r.id).items():
        setattr(r, k, v)
    r.updated_at = now()
    logged(db, admin, "redirect.edit", "redirect", r.id, reason, address=r.from_path, to=r.to_url)
    db.commit()
    return {"ok": True, "message": f"Saved the {what_it_is(r)} {r.from_path}.",
            "redirect": redirect_json(r, redirect_uses(db, [r.id]).get(r.id))}


@router.delete("/redirects/{redirect_id}")
def delete_redirect(redirect_id: int, note: Note | None = None, admin: User = Depends(require_admin_change),
                    db: Session = Depends(get_db)):
    r = redirect_or_404(db, redirect_id)
    logged(db, admin, "redirect.delete", "redirect", r.id, reason_of(note), address=r.from_path, to=r.to_url)
    message = f"Deleted the {what_it_is(r)} {r.from_path}. That address now shows the “not found” page."
    db.delete(r)
    db.commit()
    return {"ok": True, "message": message}


# ---- Admin log -----------------------------------------------------------------------------------------------------

@router.get("/log")
def admin_log(page: int = Query(1, ge=1, le=1000), admin: User = Depends(require_admin),
              db: Session = Depends(get_db)):
    who = aliased(User)
    rows = db.execute(select(AdminLog, who.display_name, who.email).outerjoin(who, who.id == AdminLog.admin_id)
                      .order_by(AdminLog.created_at.desc(), AdminLog.id.desc())
                      .offset((page - 1) * LOG_PER_PAGE).limit(LOG_PER_PAGE + 1)).all()
    return {"page": page, "more": len(rows) > LOG_PER_PAGE, "entries": [
        {"id": e.id, "created_at": iso(e.created_at), "admin": name or email, "action": e.action,
         "target_type": e.target_type, "target_id": e.target_id, "reason": e.reason, "details": e.details}
        for e, name, email in rows[:LOG_PER_PAGE]]}


# ---- Audit trail ---------------------------------------------------------------------------------------------------

AUDIT_PER_PAGE = 50
AUDIT_ACTIONS = ("INSERT", "UPDATE", "DELETE", "TRUNCATE")


def like_pattern(words: str) -> str:
    return "%" + words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def audited_tables(db: Session) -> list[str]:
    """Every table with the audit trigger on it, so the filter lists tables before they've had any changes."""
    return list(db.scalars(text("select distinct c.relname from pg_trigger t join pg_class c on c.oid = t.tgrelid "
                                "join pg_namespace s on s.oid = c.relnamespace "
                                "where t.tgname = 'audit' and s.nspname = current_schema() order by 1")))


@router.get("/audit")
def audit_trail(q: str = Query("", max_length=100), table: str = Query("", max_length=63),
                action: str = Query("", max_length=8), row: str = Query("", max_length=300),
                person: int | None = Query(None, ge=1), since: date | None = Query(None),
                until: date | None = Query(None), page: int = Query(1, ge=1, le=1000),
                admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Every change to every table, newest first. q searches the table, row, address, values and who made it;
    person is an account that made the change or whose row it was."""
    actor = aliased(User)
    query = select(AuditEntry, actor.display_name, actor.email).outerjoin(actor, actor.id == AuditEntry.actor_id)
    if table:
        query = query.where(AuditEntry.table_name == table)
    if action:
        if action not in AUDIT_ACTIONS:
            raise HTTPException(422, "Unknown kind of change.")
        query = query.where(AuditEntry.action == action)
    if row:
        query = query.where(AuditEntry.row_id == row)
    if person:
        query = query.where(or_(AuditEntry.actor_id == person, AuditEntry.user_id == person))
    if since:
        query = query.where(AuditEntry.at >= since)
    if until:
        query = query.where(AuditEntry.at < until + timedelta(days=1))
    words = q.strip()
    if words:
        like = like_pattern(words)
        query = query.where(or_(*(c.ilike(like, escape="\\") for c in (
            AuditEntry.table_name, AuditEntry.row_id, AuditEntry.source, cast(AuditEntry.old_data, Text),
            cast(AuditEntry.new_data, Text), actor.email, actor.display_name))))
    rows = db.execute(query.order_by(AuditEntry.id.desc())
                      .offset((page - 1) * AUDIT_PER_PAGE).limit(AUDIT_PER_PAGE + 1)).all()
    return {"page": page, "more": len(rows) > AUDIT_PER_PAGE, "tables": audited_tables(db), "entries": [
        {"id": e.id, "at": iso(e.at), "table": e.table_name, "action": e.action, "row_id": e.row_id,
         "user_id": e.user_id, "actor_id": e.actor_id, "actor": name or email, "source": e.source,
         "changed": e.changed, "old": e.old_data, "new": e.new_data, "forgotten_at": iso(e.forgotten_at)}
        for e, name, email in rows[:AUDIT_PER_PAGE]]}
