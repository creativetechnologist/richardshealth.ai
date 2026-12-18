"""Visits (6 Dec 2026): every page view on the site, for the admin's Visitors section.

The site's pages are files Caddy serves itself, so this app never sees them load. visits.js on every page posts each
page view here instead, with what only the browser knows (the address it came from, the screen, the time zone), and
this app adds what the request says (the visitor's address, browser and languages, and who is signed in).

Where a visit came from (source and medium) is worked out here, in this order:
  1. utm_source on the page's address (utm_medium, or "campaign")
  2. ref= or source= on the address, as some sites add
  3. an ad click id: gclid (Google ads), fbclid (Facebook), msclkid (Microsoft ads), li_fat_id (LinkedIn), ttclid
  4. the referring page: a search engine, social network, AI assistant or email service by name, else its address
  5. nothing at all: "(direct)"
A later page in the same tab (the referrer is this site) keeps the source its tab arrived from, so a visit that came
from LinkedIn counts as LinkedIn on every page it sees.

Visitors who turned analytics off ("Turn off cookies please", or Global Privacy Control) aren't recorded: visits.js
checks before sending. Rows older than 14 months are deleted, as the privacy policy says.
"""
import ipaddress
import logging
import random
import re
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlsplit

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import Text, and_, cast, delete, func, or_, select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .deps import current_session
from .models import UserSession, Visit
from .security import client_ip, require_site_request

log = logging.getLogger("site_app.visits")

KEEP = timedelta(days=426)  # 14 months
VIEWS_PER_CONNECTION = (600, 300)  # at most 300 page views from one connection in 10 minutes
SAME_TAB = timedelta(hours=4)  # how long a tab keeps the source it arrived from

_seen: dict[str, deque] = {}
_lock = threading.Lock()

# ---- where a visit came from ---------------------------------------------------------------------------------------

# (pattern for the referrer's host, source, medium), first match wins: more particular addresses first
KNOWN = [
    (r"(^|\.)gemini\.google\.", "gemini", "ai"),
    (r"(^|\.)bard\.google\.", "gemini", "ai"),
    (r"(^|\.)mail\.google\.", "gmail", "email"),
    (r"^com\.google\.android\.gm$", "gmail", "email"),
    (r"(^|\.)news\.google\.", "google news", "referral"),
    (r"(^|\.)google\.[a-z.]+$", "google", "organic"),
    (r"^com\.google\.android\.googlequicksearchbox$", "google", "organic"),
    (r"(^|\.)copilot\.microsoft\.com$", "copilot", "ai"),
    (r"(^|\.)bing\.com$", "bing", "organic"),
    (r"(^|\.)duckduckgo\.com$", "duckduckgo", "organic"),
    (r"(^|\.)search\.yahoo\.", "yahoo", "organic"),
    (r"(^|\.)yahoo\.", "yahoo", "organic"),
    (r"(^|\.)ecosia\.org$", "ecosia", "organic"),
    (r"(^|\.)search\.brave\.com$", "brave", "organic"),
    (r"(^|\.)baidu\.com$", "baidu", "organic"),
    (r"(^|\.)yandex\.", "yandex", "organic"),
    (r"(^|\.)startpage\.com$", "startpage", "organic"),
    (r"(^|\.)qwant\.com$", "qwant", "organic"),
    (r"(^|\.)(chatgpt\.com|chat\.openai\.com|openai\.com)$", "chatgpt", "ai"),
    (r"(^|\.)claude\.ai$", "claude", "ai"),
    (r"(^|\.)perplexity\.ai$", "perplexity", "ai"),
    (r"(^|\.)(you\.com|phind\.com|kagi\.com)$", None, "ai"),
    (r"(^|\.)(facebook\.com|fb\.com|fb\.me)$", "facebook", "social"),
    (r"(^|\.)instagram\.com$", "instagram", "social"),
    (r"(^|\.)threads\.(net|com)$", "threads", "social"),
    (r"(^|\.)(linkedin\.com|lnkd\.in)$", "linkedin", "social"),
    (r"^com\.linkedin\.android$", "linkedin", "social"),
    (r"(^|\.)(t\.co|twitter\.com|x\.com)$", "x", "social"),
    (r"(^|\.)reddit\.com$", "reddit", "social"),
    (r"(^|\.)(youtube\.com|youtu\.be)$", "youtube", "social"),
    (r"(^|\.)pinterest\.", "pinterest", "social"),
    (r"(^|\.)tiktok\.com$", "tiktok", "social"),
    (r"(^|\.)bsky\.app$", "bluesky", "social"),
    (r"(^|\.)(mastodon\.[a-z]+|mstdn\.[a-z]+)$", "mastodon", "social"),
    (r"(^|\.)news\.ycombinator\.com$", "hacker news", "social"),
    (r"(^|\.)(whatsapp\.com|wa\.me)$", "whatsapp", "social"),
    (r"(^|\.)(slack\.com|slack-redir\.net)$", "slack", "social"),
    (r"(^|\.)teams\.(microsoft|live)\.com$", "teams", "social"),
    (r"(^|\.)(outlook\.live\.com|outlook\.office\.com|outlook\.office365\.com)$", "outlook", "email"),
    (r"(^|\.)mail\.yahoo\.", "yahoo mail", "email"),
    (r"(^|\.)(github\.com)$", "github", "referral"),
]
KNOWN = [(re.compile(p), s, m) for p, s, m in KNOWN]

CLICK_IDS = {"gclid": ("google", "cpc"), "gbraid": ("google", "cpc"), "wbraid": ("google", "cpc"),
             "fbclid": ("facebook", "social"), "msclkid": ("bing", "cpc"), "li_fat_id": ("linkedin", "cpc"),
             "ttclid": ("tiktok", "cpc"), "twclid": ("x", "cpc")}


def host_of(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    # android-app://com.google.android.gm/ puts the app's name where the host goes
    host = (parts.hostname or "").lower()
    return host[4:] if host.startswith("www.") else host or None


def own_host() -> str:
    return host_of(settings().site_origin) or ""


def is_internal(host: str | None, request_host: str | None) -> bool:
    return bool(host) and host in {own_host(), host_of(f"//{request_host}") if request_host else None,
                                   "localhost", "127.0.0.1"}


def tidy(value: str | None, length: int = 255) -> str | None:
    value = " ".join((value or "").split())
    return value[:length] or None


def classify(params: dict, referrer_host: str | None) -> tuple[str, str, str | None]:
    """(source, medium, click_id) for a visit that arrived from outside the site."""
    click_id = next((k for k in CLICK_IDS if params.get(k)), None)
    utm = tidy(params.get("utm_source"))
    if utm:
        return utm.lower(), (tidy(params.get("utm_medium"), 50) or "campaign").lower(), click_id
    ref = tidy(params.get("ref") or params.get("source"))
    if ref:
        return ref.lower(), "referral", click_id
    if click_id:
        source, medium = CLICK_IDS[click_id]
        return source, medium, click_id
    if referrer_host:
        for pattern, source, medium in KNOWN:
            if pattern.search(referrer_host):
                return source or referrer_host, medium, None
        return referrer_host, "referral", None
    return "(direct)", "direct", None


# ---- the visitor's browser, from its user agent --------------------------------------------------------------------

BOTS = re.compile(r"bot|crawl|spider|slurp|preview|fetch|monitor|headless|lighthouse|pagespeed|phantom|puppeteer|"
                  r"playwright|selenium|python-|curl/|wget/|httpclient|okhttp|go-http|java/|axios|node-fetch|"
                  r"facebookexternalhit|embedly|quora link|whatsapp|skypeuripreview|validator", re.I)


def browser_of(ua: str) -> str | None:
    for pattern, name in ((r"Edg(e|A|iOS)?/", "Edge"), (r"OPR/|Opera", "Opera"), (r"SamsungBrowser/", "Samsung Internet"),
                          (r"Firefox/|FxiOS/", "Firefox"), (r"CriOS/|Chrome/", "Chrome"), (r"Safari/", "Safari")):
        if re.search(pattern, ua):
            return name
    return None


def os_of(ua: str) -> str | None:
    for pattern, name in ((r"iPhone|iPad|iPod", "iOS"), (r"Android", "Android"), (r"CrOS", "ChromeOS"),
                          (r"Mac OS X|Macintosh", "Mac"), (r"Windows", "Windows"), (r"Linux", "Linux")):
        if re.search(pattern, ua):
            return name
    return None


def device_of(ua: str, bot: bool) -> str:
    if bot:
        return "bot"
    if re.search(r"iPad|Tablet|(Android(?!.*Mobile))", ua):
        return "tablet"
    if re.search(r"Mobi|iPhone|iPod|Android", ua):
        return "mobile"
    return "desktop"


# ---- recording a page view -----------------------------------------------------------------------------------------

class PageView(BaseModel):
    url: str = Field(max_length=2000)  # the page's whole address, with its query
    referrer: str | None = Field(None, max_length=2000)
    title: str | None = Field(None, max_length=500)
    session: str | None = Field(None, max_length=36, pattern=r"^[A-Za-z0-9-]+$")
    landing: bool = False
    navigation: str | None = Field(None, max_length=20)
    screen: str | None = Field(None, max_length=20, pattern=r"^\d{1,5}x\d{1,5}$")
    viewport: str | None = Field(None, max_length=20, pattern=r"^\d{1,5}x\d{1,5}$")
    pixel_ratio: float | None = Field(None, ge=0, le=20)
    timezone: str | None = Field(None, max_length=60)
    languages: str | None = Field(None, max_length=200)
    connection: str | None = Field(None, max_length=10)
    webdriver: bool = False


def too_many(ip: str | None) -> bool:
    window, most = VIEWS_PER_CONNECTION
    now = time.monotonic()
    with _lock:
        seen = _seen.setdefault(ip or "unknown", deque())
        while seen and now - seen[0] > window:
            seen.popleft()
        if len(seen) >= most:
            return True
        seen.append(now)
        if len(_seen) > 5000:
            for key in [k for k, v in _seen.items() if not v or now - v[-1] > window]:
                _seen.pop(key, None)
    return False


def valid_ip(ip: str | None) -> str | None:
    try:
        return str(ipaddress.ip_address((ip or "").strip()))
    except ValueError:
        return None


router = APIRouter()


@router.post("/api/visits", status_code=204, dependencies=[Depends(require_site_request)])
def page_view(data: PageView, request: Request, s: UserSession | None = Depends(current_session),
              db: Session = Depends(get_db)):
    """From visits.js. Always 204: a page never learns anything from it."""
    ip = valid_ip(client_ip(request))
    if too_many(ip):
        return Response(status_code=204)
    page = urlsplit(data.url.strip())
    params = {k.lower(): v for k, v in parse_qsl(page.query, keep_blank_values=True)}
    referrer = tidy(data.referrer, 1000)
    ref_host = host_of(referrer)
    internal = is_internal(ref_host, request.headers.get("host"))
    source = medium = click_id = None
    if data.session and not data.landing:
        # a later page in the tab (or the same one reloaded): the source its tab arrived from
        first = db.execute(select(Visit.source, Visit.medium).where(
            Visit.session_id == data.session, Visit.at > func.now() - SAME_TAB).order_by(Visit.id).limit(1)).first()
        if first:
            source, medium = first.source, first.medium
    if source is None:
        if internal:
            source, medium = "(internal)", "internal"
        else:
            source, medium, click_id = classify(params, ref_host)
    ua = tidy(request.headers.get("user-agent"), 500) or ""
    bot = bool(BOTS.search(ua)) or data.webdriver or not ua
    db.add(Visit(
        session_id=data.session, landing=data.landing, path=tidy(page.path or "/", 500) or "/",
        query=tidy(page.query, 1000), title=tidy(data.title, 300), referrer=referrer,
        referrer_host=None if internal else ref_host, source=source[:255], medium=medium[:50],
        utm_source=tidy(params.get("utm_source")), utm_medium=tidy(params.get("utm_medium")),
        utm_campaign=tidy(params.get("utm_campaign")), utm_term=tidy(params.get("utm_term")),
        utm_content=tidy(params.get("utm_content")), click_id=click_id, ip=ip, user_agent=ua or None,
        browser=browser_of(ua), os=os_of(ua), device=device_of(ua, bot), is_bot=bot,
        country=tidy(request.headers.get("cf-ipcountry") or request.headers.get("x-country"), 2),
        language=tidy(data.languages or request.headers.get("accept-language"), 100),
        timezone=tidy(data.timezone, 60), screen=data.screen, viewport=data.viewport, pixel_ratio=data.pixel_ratio,
        connection=tidy(data.connection, 10), navigation=tidy(data.navigation, 20),
        user_id=s.user_id if s else None))
    if random.random() < 0.002:  # now and then, forget visits older than 14 months
        db.execute(delete(Visit).where(Visit.at < func.now() - KEEP))
    db.commit()
    return Response(status_code=204)


# ---- the admin's report --------------------------------------------------------------------------------------------

def arrivals():
    """A visit's first page: what counts as one visit from a source (later pages in the tab aren't new visits)."""
    return or_(Visit.landing.is_(True), and_(Visit.session_id.is_(None), Visit.medium != "internal"))


def top_sources(db: Session, hours: int, limit: int, bots: bool = False) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    where = [Visit.at >= since] + ([] if bots else [Visit.is_bot.is_(False)])
    people = func.count(func.distinct(func.concat(cast(Visit.ip, Text), "|", Visit.user_agent)))
    rows = db.execute(
        select(Visit.source, func.min(Visit.medium).label("medium"),
               func.count().filter(arrivals()).label("visits"), people.label("visitors"),
               func.count().label("pages"), func.max(Visit.at).label("last"))
        .where(*where).group_by(Visit.source)
        .order_by(func.count().filter(arrivals()).desc(), people.desc(), func.count().desc(),
                  func.max(Visit.at).desc(), Visit.source).limit(limit)).all()
    return [{"source": r.source, "medium": r.medium, "visits": r.visits, "visitors": r.visitors, "pages": r.pages,
             "last": r.last.isoformat() if r.last else None} for r in rows]


def top_campaigns(db: Session, hours: int, limit: int = 100) -> list[dict]:
    """Visits that arrived on a tagged link (18 Dec 2026), one line per campaign and post (utm_campaign and
    utm_content), for the Monday report: visits, visitors, the page views in those tabs afterwards, and which
    sources and mediums the post's links came through. Bots are left out. tools/utm.py makes the links."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    where = [Visit.at >= since, Visit.is_bot.is_(False), Visit.utm_campaign.is_not(None), arrivals()]
    people = func.count(func.distinct(func.concat(cast(Visit.ip, Text), "|", Visit.user_agent)))
    rows = db.execute(
        select(Visit.utm_campaign, Visit.utm_content, func.count().label("visits"), people.label("visitors"),
               func.string_agg(func.distinct(Visit.utm_source), ", ").label("sources"),
               func.string_agg(func.distinct(Visit.utm_medium), ", ").label("mediums"),
               func.min(Visit.at).label("first"), func.max(Visit.at).label("last"))
        .where(*where).group_by(Visit.utm_campaign, Visit.utm_content)
        .order_by(func.max(Visit.at).desc()).limit(limit)).all()
    # page views in the tabs those visits opened (the tagged page and everything after it in the same tab)
    tabs = (select(Visit.session_id.label("tab"), Visit.utm_campaign.label("campaign"),
                   Visit.utm_content.label("content"))
            .where(*where, Visit.session_id.is_not(None)).distinct().subquery())
    pages = {(c, k): n for c, k, n in db.execute(
        select(tabs.c.campaign, tabs.c.content, func.count(Visit.id))
        .join(Visit, Visit.session_id == tabs.c.tab).where(Visit.at >= since)
        .group_by(tabs.c.campaign, tabs.c.content)).all()}
    return [{"campaign": r.utm_campaign, "content": r.utm_content, "visits": r.visits, "visitors": r.visitors,
             "pages": pages.get((r.utm_campaign, r.utm_content), r.visits), "sources": r.sources,
             "mediums": r.mediums, "first": r.first.isoformat() if r.first else None,
             "last": r.last.isoformat() if r.last else None} for r in rows]


def totals(db: Session, hours: int, bots: bool = False) -> dict:
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    where = [Visit.at >= since] + ([] if bots else [Visit.is_bot.is_(False)])
    r = db.execute(select(func.count().filter(arrivals()), func.count(
        func.distinct(func.concat(cast(Visit.ip, Text), "|", Visit.user_agent))), func.count(),
        func.count().filter(Visit.is_bot.is_(True))).where(*where)).one()
    bots_seen = r[3] if bots else db.scalar(select(func.count()).where(Visit.at >= since, Visit.is_bot.is_(True)))
    return {"visits": r[0], "visitors": r[1], "pages": r[2], "bots": bots_seen}


def top_of(db: Session, column, hours: int, limit: int = 10) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = db.execute(select(column, func.count()).where(Visit.at >= since, Visit.is_bot.is_(False))
                      .group_by(column).order_by(func.count().desc()).limit(limit)).all()
    return [{"name": name, "count": n} for name, n in rows]
