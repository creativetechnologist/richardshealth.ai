"""The forum (plan phase 3): boards, topics, posts, likes, reports and search.

Who sees what:
- live: everyone.
- held: matched the publishing exclusion list. Only its author sees it ("waiting for approval"), until Richard
  approves it in the admin (phase 5). It is never sent to anyone else's browser, never searched and never emailed.
- hidden: hidden by Richard. Nobody sees it here.
- deleted by its author: stays as a placeholder in the topic (so replies still make sense), with no words or name.
Posts are plain text. The site's pages show them as text, never as HTML (phase 4).
"""
import math
import re
import unicodedata
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import and_, delete, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from . import alerts, guard, notify
from .auth import tidy_up, valid_ip
from .db import get_db
from .deps import current_user, require_user
from .models import Board, Like, Post, Report, Topic, User
from .security import client_ip, require_site_request

router = APIRouter(prefix="/api")

TOPICS_PER_PAGE = 20
POSTS_PER_PAGE = 30
RESULTS_PER_PAGE = 20
DELETED_BODY = "(deleted)"
HELD_MESSAGE = "Thanks. Your post is waiting for approval before anyone else can see it."
# (over how long, how many): stops one person flooding the forum
POST_LIMITS = [(timedelta(seconds=15), 1), (timedelta(minutes=10), 8), (timedelta(days=1), 50)]
TOPIC_LIMITS = [(timedelta(hours=1), 3), (timedelta(days=1), 10)]
REPORT_LIMITS = [(timedelta(hours=1), 10)]
# marks around the words that matched a search; private-use characters, so they never clash with what people write
MARK_START, MARK_END = "", ""


# ---- rules shared by everything that writes ------------------------------------------------------------------------

def require_active(user: User = Depends(require_user)) -> User:
    if user.banned_at:
        raise HTTPException(403, "Your account has been suspended.")
    return user


def require_poster(user: User = Depends(require_active)) -> User:
    if not user.display_name:
        raise HTTPException(403, "Please choose a display name before you post.")
    return user


def must_hold(words: str) -> bool:
    """True when the words match the publishing exclusion list, so they wait for Richard's approval."""
    try:
        return guard.matches(words)
    except guard.GuardNotConfigured:
        alerts.failure("posting isn’t switched on", "Someone tried to post, but PUBLISH_EXCLUSIONS isn’t set on the "
                       "site-app service, so nobody can.", kind="no-exclusions")
        raise HTTPException(503, "Posting isn’t switched on yet. Please try again later.")


def honeypot(value: str | None):
    """The pages have a hidden "website" box. People never see it; bots fill it in."""
    if value:
        raise HTTPException(400, "Please try again.")


def clean_body(value: str) -> str:
    body = unicodedata.normalize("NFC", (value or "").replace("\r\n", "\n").replace("\r", "\n")).strip()
    body = re.sub(r"\n{3,}", "\n\n", body)
    if not 1 <= len(body) <= 10000:
        raise HTTPException(422, "Posts need between 1 and 10,000 characters.")
    return body


def clean_title(value: str) -> str:
    title = " ".join(unicodedata.normalize("NFC", value or "").split())
    if not 5 <= len(title) <= 120:
        raise HTTPException(422, "Titles need between 5 and 120 characters.")
    return title


def slugify(title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:80].rstrip("-") or "topic"


def unique_slug(db: Session, board_id: int, title: str) -> str:
    base = slugify(title)
    # the address stays the same even if the title is edited later, so it must never carry an excluded term
    if must_hold(title) or must_hold(base.replace("-", " ")):
        base = "topic"
    slug, n = base, 2
    while db.scalar(select(func.count()).select_from(Topic).where(Topic.board_id == board_id, Topic.slug == slug)):
        slug, n = f"{base}-{n}", n + 1
    return slug


def check_limits(db: Session, model, column, value, limits):
    for window, most in limits:
        count = db.scalar(select(func.count()).select_from(model).where(column == value,
                                                                        model.created_at > func.now() - window))
        if count >= most:
            raise HTTPException(429, "You’re going a little fast. Please wait a moment and try again.",
                                headers={"Retry-After": str(int(window.total_seconds()))})


# ---- who sees what -------------------------------------------------------------------------------------------------

def topic_visible(user: User | None):
    if user is None:
        return Topic.status == "live"
    return or_(Topic.status == "live", and_(Topic.status == "held", Topic.user_id == user.id))


def post_visible(user: User | None):
    if user is None:
        return Post.status == "live"
    return or_(Post.status == "live", and_(Post.status == "held", Post.user_id == user.id))


def board_or_404(db: Session, slug: str) -> Board:
    board = db.scalars(select(Board).where(Board.slug == slug)).first()
    if not board:
        raise HTTPException(404, "That board isn’t here.")
    return board


def first_post_id(db: Session, topic_id: int) -> int | None:
    return db.scalar(select(func.min(Post.id)).where(Post.topic_id == topic_id))


def live_post_or_404(db: Session, post_id: int) -> tuple[Post, Topic]:
    post = db.get(Post, post_id)
    topic = db.get(Topic, post.topic_id) if post else None
    if not post or post.status != "live" or post.deleted_at or topic.status != "live":
        raise HTTPException(404, "That post isn’t here.")
    return post, topic


def own_post_or_404(db: Session, post_id: int, user: User) -> tuple[Post, Topic]:
    post = db.get(Post, post_id)
    topic = db.get(Topic, post.topic_id) if post else None
    if not post or post.deleted_at or post.status == "hidden" or topic.status == "hidden":
        raise HTTPException(404, "That post isn’t here.")
    if post.user_id != user.id:
        raise HTTPException(403, "You can only change your own posts.")
    return post, topic


# ---- what the pages get --------------------------------------------------------------------------------------------

def iso(dt):
    return dt.isoformat() if dt else None


def topic_url(board_slug: str, topic_slug: str) -> str:
    return f"/comments/{board_slug}/{topic_slug}"


def board_json(b: Board) -> dict:
    return {"slug": b.slug, "name": b.name, "description": b.description, "url": f"/comments/{b.slug}"}


def topic_json(t: Topic, board_slug: str, author: str | None, user: User | None) -> dict:
    return {"id": t.id, "title": t.title, "slug": t.slug, "board": board_slug, "url": topic_url(board_slug, t.slug),
            "author": author or "Deleted account", "mine": bool(user and t.user_id == user.id),
            "pinned": t.pinned, "locked": t.locked, "held": t.status == "held",
            "created_at": iso(t.created_at), "last_post_at": iso(t.last_post_at)}


def excerpt(text: str, length: int = 200) -> str:
    return text if len(text) <= length else text[:length].rstrip() + "…"


def post_json(p: Post, author: str, likes: int, liked: bool, user: User | None, quotes: dict, first_id: int | None):
    deleted = p.deleted_at is not None
    quote = None
    if p.quoted_post_id:
        quote = quotes.get(p.quoted_post_id) or {"post_id": p.quoted_post_id, "unavailable": True}
    return {"id": p.id, "author": None if deleted else author, "body": None if deleted else p.body,
            "deleted": deleted, "first": p.id == first_id, "held": p.status == "held",
            "mine": bool(user and p.user_id == user.id and not deleted),
            "likes": likes, "liked": bool(liked), "quote": quote,
            "created_at": iso(p.created_at), "edited_at": iso(p.edited_at)}


def posts_json(db: Session, rows, user: User | None, topic_id: int, first_id: int | None) -> list[dict]:
    ids = {p.quoted_post_id for p, *_ in rows if p.quoted_post_id}
    quotes = {}
    if ids:
        for qid, body, name in db.execute(select(Post.id, Post.body, User.display_name).join(User, User.id == Post.user_id)
                                          .where(Post.id.in_(ids), Post.topic_id == topic_id, Post.status == "live",
                                                 Post.deleted_at.is_(None))):
            quotes[qid] = {"post_id": qid, "author": name, "excerpt": excerpt(body)}
    out = []
    for row in rows:
        p, name, likes = row[0], row[1], row[2]
        liked = row[3] if len(row) > 3 else False
        out.append(post_json(p, name, likes, liked, user, quotes, first_id))
    return out


def one_post_json(db: Session, p: Post, user: User) -> dict:
    likes = db.scalar(select(func.count()).select_from(Like).where(Like.post_id == p.id))
    return posts_json(db, [(p, user.display_name, likes, False)], user, p.topic_id, first_post_id(db, p.topic_id))[0]


def pages(total: int, per_page: int) -> int:
    return max(1, math.ceil(total / per_page))


# ---- reading -------------------------------------------------------------------------------------------------------

@router.get("/boards")
def boards(db: Session = Depends(get_db)):
    topics = (select(func.count()).select_from(Topic).where(Topic.board_id == Board.id, Topic.status == "live")
              .scalar_subquery())
    last = select(func.max(Topic.last_post_at)).where(Topic.board_id == Board.id, Topic.status == "live").scalar_subquery()
    rows = db.execute(select(Board, topics, last).order_by(Board.position)).all()
    return {"boards": [{**board_json(b), "topics": n, "last_post_at": iso(when)} for b, n, when in rows]}


@router.get("/boards/{slug}")
def board(slug: str, page: int = Query(1, ge=1, le=1000), user: User | None = Depends(current_user),
          db: Session = Depends(get_db)):
    b = board_or_404(db, slug)
    seen = and_(Topic.board_id == b.id, topic_visible(user))
    total = db.scalar(select(func.count()).select_from(Topic).where(seen))
    posts = (select(func.count()).select_from(Post)
             .where(Post.topic_id == Topic.id, Post.status == "live", Post.deleted_at.is_(None)).scalar_subquery())
    rows = db.execute(select(Topic, User.display_name, posts).outerjoin(User, User.id == Topic.user_id).where(seen)
                      .order_by(Topic.pinned.desc(), Topic.last_post_at.desc(), Topic.id.desc())
                      .offset((page - 1) * TOPICS_PER_PAGE).limit(TOPICS_PER_PAGE)).all()
    return {"board": board_json(b), "page": page, "pages": pages(total, TOPICS_PER_PAGE),
            "topics": [{**topic_json(t, b.slug, name, user), "posts": n} for t, name, n in rows]}


@router.get("/boards/{slug}/topics/{topic_slug}")
def topic(slug: str, topic_slug: str, page: int = Query(1, ge=1, le=1000), post: int | None = Query(None, ge=1),
          user: User | None = Depends(current_user), db: Session = Depends(get_db)):
    """One page of a topic's posts. With ?post=<id>, the page that post is on (links in emails and search results)."""
    b = board_or_404(db, slug)
    row = db.execute(select(Topic, User.display_name).outerjoin(User, User.id == Topic.user_id)
                     .where(Topic.board_id == b.id, Topic.slug == topic_slug, topic_visible(user))).first()
    if not row:
        raise HTTPException(404, "That topic isn’t here.")
    t, author = row
    seen = and_(Post.topic_id == t.id, post_visible(user))
    total = db.scalar(select(func.count()).select_from(Post).where(seen))
    target = db.scalar(select(Post).where(seen, Post.id == post)) if post else None
    if target:  # posts come oldest first, so count the ones before it
        before = db.scalar(select(func.count()).select_from(Post).where(
            seen, or_(Post.created_at < target.created_at, and_(Post.created_at == target.created_at, Post.id < target.id))))
        page = before // POSTS_PER_PAGE + 1
    likes = select(func.count()).select_from(Like).where(Like.post_id == Post.id).scalar_subquery()
    columns = [Post, User.display_name, likes]
    if user:
        columns.append(exists().where(Like.post_id == Post.id, Like.user_id == user.id))
    rows = db.execute(select(*columns).join(User, User.id == Post.user_id).where(seen)
                      .order_by(Post.created_at, Post.id)
                      .offset((page - 1) * POSTS_PER_PAGE).limit(POSTS_PER_PAGE)).all()
    first = first_post_id(db, t.id)
    return {"board": board_json(b), "topic": {**topic_json(t, b.slug, author, user), "first_post_id": first},
            "page": page, "pages": pages(total, POSTS_PER_PAGE), "posts": posts_json(db, rows, user, t.id, first)}


# ---- writing -------------------------------------------------------------------------------------------------------

class NewTopic(BaseModel):
    title: str
    body: str
    website: str | None = None  # the hidden box bots fill in


@router.post("/boards/{slug}/topics", status_code=201, dependencies=[Depends(require_site_request)])
def new_topic(slug: str, data: NewTopic, background: BackgroundTasks, user: User = Depends(require_poster),
              db: Session = Depends(get_db)):
    honeypot(data.website)
    b = board_or_404(db, slug)
    title, body = clean_title(data.title), clean_body(data.body)
    check_limits(db, Topic, Topic.user_id, user.id, TOPIC_LIMITS)
    check_limits(db, Post, Post.user_id, user.id, POST_LIMITS)
    held = must_hold(title) or must_hold(body)
    status = "held" if held else "live"
    t = Topic(board_id=b.id, user_id=user.id, title=title, slug=unique_slug(db, b.id, title), status=status)
    db.add(t)
    try:
        db.flush()
    except IntegrityError:  # someone took the same address a moment ago
        db.rollback()
        raise HTTPException(409, "Please try again.")
    p = Post(topic_id=t.id, user_id=user.id, body=body, status="held" if must_hold(body) else "live")
    db.add(p)
    db.commit()
    db.refresh(t)
    background.add_task(notify.post_alert, p.id)
    return {"topic": {**topic_json(t, b.slug, user.display_name, user), "first_post_id": p.id}, "held": held,
            "message": HELD_MESSAGE if held else "Your topic is up."}


class NewPost(BaseModel):
    body: str
    quoted_post_id: int | None = None
    website: str | None = None


@router.post("/topics/{topic_id}/posts", status_code=201, dependencies=[Depends(require_site_request)])
def reply(topic_id: int, data: NewPost, background: BackgroundTasks, user: User = Depends(require_poster),
          db: Session = Depends(get_db)):
    honeypot(data.website)
    t = db.get(Topic, topic_id)
    if not t or t.status != "live":
        raise HTTPException(404, "That topic isn’t here.")
    if t.locked:
        raise HTTPException(403, "This topic is closed to new replies.")
    body = clean_body(data.body)
    if data.quoted_post_id is not None:
        q = db.get(Post, data.quoted_post_id)
        if not q or q.topic_id != t.id or q.status != "live" or q.deleted_at:
            raise HTTPException(422, "That post can’t be quoted.")
    check_limits(db, Post, Post.user_id, user.id, POST_LIMITS)
    held = must_hold(body)
    p = Post(topic_id=t.id, user_id=user.id, body=body, quoted_post_id=data.quoted_post_id,
             status="held" if held else "live")
    db.add(p)
    if not held:
        t.last_post_at = func.now()
    db.commit()
    db.refresh(p)
    if not held:
        background.add_task(notify.reply_posted, p.id)
    background.add_task(notify.post_alert, p.id)
    return {"post": one_post_json(db, p, user), "held": held,
            "message": HELD_MESSAGE if held else "Your reply is up."}


class EditPost(BaseModel):
    body: str


@router.patch("/posts/{post_id}", dependencies=[Depends(require_site_request)])
def edit_post(post_id: int, data: EditPost, background: BackgroundTasks, user: User = Depends(require_poster),
              db: Session = Depends(get_db)):
    p, t = own_post_or_404(db, post_id, user)
    body = clean_body(data.body)
    held = must_hold(body)
    was_held = p.status == "held"
    p.body, p.edited_at, p.status = body, func.now(), "held" if held else "live"
    if p.id == first_post_id(db, t.id):
        t.status = "held" if held or must_hold(t.title) else "live"
    if was_held and not held and t.status == "live":
        t.last_post_at = func.now()
    db.commit()
    db.refresh(p)
    if held and not was_held:
        background.add_task(notify.post_alert, p.id, True)
    elif not held and t.status == "live":
        board_slug = db.get(Board, t.board_id).slug
        what = "edited their opening post" if p.id == first_post_id(db, t.id) else "edited a reply"
        background.add_task(alerts.edited, user.display_name, user.email, what, t.title, body, board_slug, t.slug, p.id)
    return {"post": one_post_json(db, p, user), "held": held,
            "message": HELD_MESSAGE if held else "Your post has been updated."}


class EditTopic(BaseModel):
    title: str


@router.patch("/topics/{topic_id}", dependencies=[Depends(require_site_request)])
def edit_topic(topic_id: int, data: EditTopic, background: BackgroundTasks, user: User = Depends(require_poster),
               db: Session = Depends(get_db)):
    t = db.get(Topic, topic_id)
    if not t or t.status == "hidden":
        raise HTTPException(404, "That topic isn’t here.")
    if t.user_id != user.id:
        raise HTTPException(403, "You can only change your own topics.")
    title = clean_title(data.title)
    first = db.get(Post, first_post_id(db, t.id))
    held = must_hold(title) or bool(first and not first.deleted_at and first.status == "held")
    was_held = t.status == "held"
    old_title = t.title
    t.title, t.status = title, "held" if held else "live"  # the address (slug) stays the same
    db.commit()
    board_slug = db.get(Board, t.board_id).slug
    if held and not was_held and first:
        background.add_task(notify.post_alert, first.id, True)
    elif not held and first and title != old_title:
        background.add_task(alerts.renamed, user.display_name, user.email, old_title, title, board_slug, t.slug,
                            first.id)
    return {"topic": topic_json(t, board_slug, user.display_name, user), "held": held,
            "message": HELD_MESSAGE if held else "Your title has been updated."}


@router.delete("/posts/{post_id}", dependencies=[Depends(require_site_request)])
def delete_post(post_id: int, background: BackgroundTasks, user: User = Depends(require_user),
                db: Session = Depends(get_db)):
    p, t = own_post_or_404(db, post_id, user)
    # a held topic's title may match the exclusion list, so it stays out of the email
    title, board_name = (t.title if t.status == "live" else "a topic waiting for approval"), db.get(Board, t.board_id).name
    others = db.scalar(select(func.count()).select_from(Post)
                       .where(Post.topic_id == t.id, Post.id != p.id, Post.deleted_at.is_(None)))
    if p.id == first_post_id(db, t.id) and not others:
        db.delete(t)  # an opening post nobody replied to: the whole topic goes
        db.commit()
        background.add_task(alerts.deleted, user.display_name or "Someone", user.email, title, board_name, True)
        return {"ok": True, "topic_deleted": True}
    # otherwise a placeholder stays, so replies still make sense; the words are gone for good
    p.deleted_at, p.body = func.now(), DELETED_BODY
    db.execute(delete(Like).where(Like.post_id == p.id))
    db.commit()
    background.add_task(alerts.deleted, user.display_name or "Someone", user.email, title, board_name, False)
    return {"ok": True, "topic_deleted": False}


# ---- likes and reports ---------------------------------------------------------------------------------------------

def like_count(db: Session, post_id: int) -> int:
    return db.scalar(select(func.count()).select_from(Like).where(Like.post_id == post_id))


@router.put("/posts/{post_id}/like", dependencies=[Depends(require_site_request)])
def like(post_id: int, background: BackgroundTasks, user: User = Depends(require_active),
         db: Session = Depends(get_db)):
    p, t = live_post_or_404(db, post_id)
    if p.user_id == user.id:
        raise HTTPException(422, "You can’t like your own post.")
    changed = db.execute(insert(Like).values(user_id=user.id, post_id=p.id).on_conflict_do_nothing()
                         .returning(Like.post_id)).first()
    db.commit()
    likes = like_count(db, p.id)
    if changed:
        like_alert(background, db, user, p, t, likes, True)
    return {"likes": likes, "liked": True}


def like_alert(background: BackgroundTasks, db: Session, user: User, p: Post, t: Topic, likes: int, on: bool):
    author = db.get(User, p.user_id)
    board_slug = db.get(Board, t.board_id).slug
    background.add_task(alerts.liked, user.display_name or "Someone", user.email, author.display_name or "someone",
                        t.title, p.body, board_slug, t.slug, p.id, likes, on)


@router.delete("/posts/{post_id}/like", dependencies=[Depends(require_site_request)])
def unlike(post_id: int, background: BackgroundTasks, user: User = Depends(require_active),
           db: Session = Depends(get_db)):
    p, t = live_post_or_404(db, post_id)
    changed = db.execute(delete(Like).where(Like.user_id == user.id, Like.post_id == p.id)
                         .returning(Like.post_id)).first()
    db.commit()
    likes = like_count(db, p.id)
    if changed:
        like_alert(background, db, user, p, t, likes, False)
    return {"likes": likes, "liked": False}


class NewReport(BaseModel):
    reason: str
    website: str | None = None


@router.post("/posts/{post_id}/reports", status_code=201, dependencies=[Depends(require_site_request)])
def report(post_id: int, data: NewReport, request: Request, background: BackgroundTasks,
           user: User | None = Depends(current_user), db: Session = Depends(get_db)):
    """Anyone can report a post, signed in or not. Reports are only for Richard, so they aren't checked or shown."""
    honeypot(data.website)
    p, _ = live_post_or_404(db, post_id)
    if user and user.banned_at:
        raise HTTPException(403, "Your account has been suspended.")
    reason = (data.reason or "").strip()
    if not 3 <= len(reason) <= 1000:
        raise HTTPException(422, "Please say briefly what’s wrong (up to 1,000 characters).")
    ip = valid_ip(client_ip(request))
    tidy_up(db)
    if user:
        already = db.scalar(select(func.count()).select_from(Report).where(
            Report.post_id == p.id, Report.reporter_id == user.id, Report.resolved_at.is_(None)))
        if already:
            return JSONResponse({"ok": True, "message": "You’ve already reported this post. Thank you."})
        check_limits(db, Report, Report.reporter_id, user.id, REPORT_LIMITS)
    elif ip:
        check_limits(db, Report, Report.ip, ip, REPORT_LIMITS)
    r = Report(post_id=p.id, reporter_id=user.id if user else None, ip=ip, reason=reason)
    db.add(r)
    db.commit()
    background.add_task(notify.report_alert, r.id)
    return {"ok": True, "message": "Thank you. Richard will look at it within 2 days."}


# ---- search --------------------------------------------------------------------------------------------------------

def marked(text: str) -> list[dict]:
    """ts_headline's text, as pieces the page can show safely: [{"text": ..., "match": True/False}, ...]."""
    out = []
    for i, piece in enumerate(re.split(f"[{MARK_START}{MARK_END}]", text or "")):
        if piece:
            out.append({"text": piece, "match": i % 2 == 1})
    return out


@router.get("/search")
def search(q: str = Query("", max_length=200), page: int = Query(1, ge=1, le=100), db: Session = Depends(get_db)):
    words = " ".join(q.split())
    if len(words) < 2:
        raise HTTPException(422, "Please type at least 2 characters.")
    query = func.websearch_to_tsquery("english", words)
    opening = aliased(Post)
    first = select(func.min(opening.id)).where(opening.topic_id == Topic.id).scalar_subquery()
    rank = func.ts_rank(Post.search, query) + func.ts_rank(Topic.search, query)
    options = (f'StartSel="{MARK_START}", StopSel="{MARK_END}", MaxWords=35, MinWords=15, '
               f'MaxFragments=2, FragmentDelimiter=" … "')
    headline = func.ts_headline("english", Post.body, query, options)
    rows = db.execute(
        select(Post.id, Post.created_at, User.display_name, Topic.title, Topic.slug, Board.slug, Board.name, headline)
        .join(Topic, Topic.id == Post.topic_id).join(Board, Board.id == Topic.board_id)
        .join(User, User.id == Post.user_id)
        .where(Post.status == "live", Post.deleted_at.is_(None), Topic.status == "live",
               or_(Post.search.op("@@")(query), and_(Topic.search.op("@@")(query), Post.id == first)))
        .order_by(rank.desc(), Post.created_at.desc(), Post.id.desc())
        .offset((page - 1) * RESULTS_PER_PAGE).limit(RESULTS_PER_PAGE + 1)).all()
    results = [{"post_id": pid, "url": f"{topic_url(bslug, tslug)}#post-{pid}", "topic": title, "board": bname,
                "author": name, "created_at": iso(created), "excerpt": marked(head)}
               for pid, created, name, title, tslug, bslug, bname, head in rows[:RESULTS_PER_PAGE]]
    return {"query": words, "page": page, "more": len(rows) > RESULTS_PER_PAGE, "results": results}
