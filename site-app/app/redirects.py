"""Redirects and short links (19 Dec 2026): addresses the admin sends somewhere else, set at /admin/redirects.

Two kinds, told apart by the address:
- Short links for posts, /go/<name> (lower case words joined by hyphens). Each lands on its page with the post's UTM
  tags added, so the admin's Visitors section shows which post brought each visit. Temporary (302) to start with, so
  a short link can be pointed somewhere new later without browsers remembering the old place.
- Old addresses (anything else), sent on to a page of the site or to another site. Permanent (301) to start with.

Both only answer addresses nothing else on the site answers: before Caddy shows the 404 page (the Caddyfile's
handle_errors) it asks GET /api/redirect/<address>, and shows the 404 page if this answers 404. So a redirect from an
address that is a page of the site never fires. /api, /admin and /comments are refused (the site answers those
itself), and so is anything that would loop, including through other redirects.

The visitor's own query is passed on: their tags are added after the link's own, and the link's own win. Each use is
counted by day in redirect_uses, with link checkers and preview fetchers (bots) counted apart.
"""
import re
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .deps import now
from .models import Redirect, RedirectUse
from .visits import BOTS

router = APIRouter()

SHORT = "/go/"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# The same lists as tools/utm.py in the repo's root, so a short link's tags are spelt like every other tagged link.
# Change both together.
SOURCES = ("bluesky", "hackernews", "instagram", "linkedin", "outreach", "reddit", "threads", "tiktok", "x", "youtube")
MEDIUMS = {
    "social": "your own posts",
    "bio": "profile links",
    "dm": "Instagram comment-to-DM replies",
    "email": "press pitches and outreach",
    "share": "readers' share buttons",
    "paid": "the January test ad",
}
THEMES = ("story-so-far", "christmas", "new-year", "how-i-did-it", "data-and-build", "the-test", "the-result")
TAGS = ("utm_source", "utm_medium", "utm_campaign", "utm_content")
# the site answers these itself, so a redirect from them would never be asked for
RESERVED = ("/api", "/admin", "/comments")
SAFE_PATH = re.compile(r"^/[^\s?#<>\"\\^`{|}]*$")
MAX_HOPS = 10


class Invalid(ValueError):
    """A redirect that can't be saved, in words for the admin."""


def own_hosts() -> set[str]:
    host = (urlsplit(settings().site_origin).hostname or "").lower()
    return {host, f"www.{host}", "richardshealth.ai", "www.richardshealth.ai"}


def tidy_path(path: str) -> str:
    """An address as Caddy asks for it: one "/" between parts, none on the end, no ".html" (Caddy moves both), and a
    short link's name in lower case."""
    path = re.sub(r"/{2,}", "/", path)
    while len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    if path.lower().endswith(".html"):
        path = path[:-5] or "/"
    if path.lower().startswith(SHORT):
        path = path.lower()
    return path


def lookup_key(path: str) -> str:
    return tidy_path("/" + unquote(path or "").lstrip("/"))


def clean_from(value: str | None) -> str:
    """The address a redirect answers. A whole address on this site is fine (its path is kept)."""
    v = " ".join((value or "").split())
    if not v:
        raise Invalid("Please enter the address to redirect.")
    if v.lower().startswith(("http://", "https://")):
        parts = urlsplit(v)
        if (parts.hostname or "").lower() not in own_hosts():
            raise Invalid("The address to redirect has to be on this site, like /old-page.")
        if parts.query or parts.fragment:
            raise Invalid("Leave the ?… or #… part off the address to redirect: it answers that address whatever "
                          "comes after it, and passes the rest on.")
        v = parts.path or "/"
    if "?" in v or "#" in v:
        raise Invalid("Leave the ?… or #… part off the address to redirect: it answers that address whatever comes "
                      "after it, and passes the rest on.")
    v = tidy_path("/" + unquote(v).lstrip("/"))
    if v == "/":
        raise Invalid("The home page can’t be redirected.")
    if not SAFE_PATH.match(v) or len(v) > 300:
        raise Invalid("That address has characters an address can’t have, or is too long (300 at most).")
    for r in RESERVED:
        if v.lower() == r or v.lower().startswith(r + "/"):
            raise Invalid(f"Addresses under {r} can’t be redirected: the site answers them itself.")
    if v == "/go":
        raise Invalid("Give the short link a name, like /go/hba1c.")
    if v.startswith(SHORT) and not SLUG.match(v[len(SHORT):]):
        raise Invalid("A short link’s name is lower case words joined by hyphens, with no “/”, like /go/hba1c.")
    return v


def clean_to(value: str | None) -> str:
    """Where it goes: a page of the site (/press, with a ?query or #part if wanted) or a whole address elsewhere."""
    v = (value or "").strip()
    if not v:
        raise Invalid("Please enter where it should go.")
    if any(c.isspace() for c in v) or len(v) > 1000:
        raise Invalid("Where it goes can’t have spaces, and has to be under 1,000 characters.")
    parts = urlsplit(v)
    if parts.scheme or v.startswith("//"):
        if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
            raise Invalid("Where it goes is a page of this site, starting with /, or a whole address starting with "
                          "https://.")
        if parts.hostname.lower() not in own_hosts():
            return v
        parts = urlsplit(urlunsplit(("", "", parts.path or "/", parts.query, parts.fragment)))
    elif not v.startswith("/"):
        raise Invalid("Where it goes is a page of this site, starting with /, or a whole address starting with "
                      "https://.")
    path = tidy_path(parts.path or "/")
    if path.lower() == "/api" or path.lower().startswith("/api/"):
        raise Invalid("A redirect can’t go to the site app’s own addresses (/api).")
    return urlunsplit(("", "", path, parts.query, parts.fragment))


def site_path(to_url: str) -> str | None:
    """The path a redirect goes to, when it's on this site, for checking loops."""
    return None if urlsplit(to_url).scheme else lookup_key(urlsplit(to_url).path)


def clean_tags(source, medium, campaign, content) -> dict:
    """The UTM tags a link lands with: none, or a source, a medium and a campaign (and a content if wanted)."""
    words = [" ".join((w or "").split()).lower() or None for w in (source, medium, campaign, content)]
    source, medium, campaign, content = words
    if not any(words):
        return dict.fromkeys(TAGS)
    if not (source and medium and campaign):
        raise Invalid("Tags need a source, a medium and a campaign (content is optional), or none at all.")
    if source not in SOURCES:
        raise Invalid(f"The source has to be one of: {', '.join(SOURCES)}.")
    if medium not in MEDIUMS:
        raise Invalid(f"The medium has to be one of: {', '.join(MEDIUMS)}.")
    for name, w in (("campaign", campaign), ("content", content)):
        if w and (not SLUG.match(w) or len(w) > 100):
            raise Invalid(f"The {name} is lower case words joined by hyphens, like 2026-12-21-54kg.")
    return dict(zip(TAGS, (source, medium, campaign, content)))


def check_loops(db: Session, from_path: str, to_url: str, self_id: int | None) -> None:
    """Follows where the redirect would go, through any other redirects, and refuses it if it comes back."""
    seen = {from_path}
    target = site_path(to_url)
    for _ in range(MAX_HOPS):
        if target is None:
            return
        if target in seen:
            raise Invalid("That would make a loop: following it comes back to " +
                          ("itself." if target == from_path else f"{target}, which leads back here."))
        nxt = db.scalar(select(Redirect).where(Redirect.from_path == target,
                                               *([Redirect.id != self_id] if self_id else [])))
        if nxt is None:
            return
        seen.add(target)
        target = site_path(nxt.to_url)
    raise Invalid(f"That goes through more than {MAX_HOPS} redirects. Point it straight at where it should end up.")


def prepare(db: Session, data, self_id: int | None = None) -> dict:
    """The cleaned columns for a new or changed redirect, or Invalid."""
    from_path = clean_from(data.from_path)
    to_url = clean_to(data.to_url)
    tags = clean_tags(data.utm_source, data.utm_medium, data.utm_campaign, data.utm_content)
    note = " ".join((data.note or "").split()) or None
    if note and len(note) > 300:
        raise Invalid("Please keep the note under 300 characters.")
    check_loops(db, from_path, to_url, self_id)
    clash = db.scalar(select(Redirect.id).where(Redirect.from_path == from_path,
                                                *([Redirect.id != self_id] if self_id else [])))
    if clash:
        raise Invalid(f"{from_path} already has a redirect. Change that one instead.")
    permanent = data.permanent if data.permanent is not None else not from_path.startswith(SHORT)
    return {"from_path": from_path, "to_url": to_url, "permanent": permanent, "note": note, **tags}


def landing_url(r: Redirect, visitor_query: str = "") -> str:
    """Where a use of the redirect lands: its address, with its tags, then the visitor's own query."""
    parts = urlsplit(r.to_url)
    if not parts.scheme:
        origin = urlsplit(settings().site_origin)
        parts = parts._replace(scheme=origin.scheme, netloc=origin.netloc)
    tags = [(k, getattr(r, k)) for k in TAGS if getattr(r, k)]
    tagged = {k for k, _ in tags}
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in tagged] + tags
    have = {k for k, _ in query}
    query += [(k, v) for k, v in parse_qsl(visitor_query or "", keep_blank_values=True) if k not in have]
    return urlunsplit(parts._replace(query=urlencode(query)))


def count_use(db: Session, redirect_id: int, bot: bool) -> None:
    one, other = (0, 1) if bot else (1, 0)
    stmt = insert(RedirectUse).values(redirect_id=redirect_id, day=now().date(), uses=one, bot_uses=other)
    stmt = stmt.on_conflict_do_update(index_elements=["redirect_id", "day"], set_={
        "uses": RedirectUse.uses + one, "bot_uses": RedirectUse.bot_uses + other, "last_used_at": now()})
    try:
        db.execute(stmt)
        db.commit()
    except SQLAlchemyError:  # a use that can't be counted still goes where it should
        db.rollback()


@router.api_route("/api/redirect/{path:path}", methods=["GET", "HEAD"])
def follow(path: str, request: Request, db: Session = Depends(get_db)):
    """Asked by Caddy for an address that isn't on the site, before it shows the 404 page."""
    r = db.scalar(select(Redirect).where(Redirect.from_path == lookup_key(path)))
    if r is None:
        raise HTTPException(404, "There’s no redirect for that address.")
    if request.method == "GET":
        ua = request.headers.get("user-agent", "")
        count_use(db, r.id, bool(BOTS.search(ua)) or not ua)
    # Browsers keep a 301 for good unless told otherwise, so even a permanent one is checked with the site each time
    # (as Caddy says of every page): a change in the admin then reaches everyone straight away.
    return Response(status_code=301 if r.permanent else 302, headers={
        "Location": landing_url(r, request.url.query),
        "Cache-Control": "no-cache" if r.permanent else "no-store",
    })
