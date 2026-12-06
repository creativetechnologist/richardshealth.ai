"""Watching the site for errors (6 Dec 2026), shown in the admin's Errors section.

Two kinds:
- browser: errors.js on every page posts a script failing, or a file not loading, to /api/errors.
- server: any unexpected error in this app, caught in main.py, which still answers with a plain "something went
  wrong". main.py also emails about it through alerts.failure, so this file doesn't.

The same error again adds to its count (grouped by a hash of its kind, message and where it happened). A new browser
error, or one marked fixed that comes back, emails Richard at ALERT_EMAIL, at most once every 10 minutes.

What's kept never says who it happened to: no address, account, cookie or query string. Email addresses in error
text are blanked out. The browser's user agent is kept (it says which browser broke, nothing about the person).
"""
import hashlib
import logging
import re
import threading
import time
import traceback
from collections import deque

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import mail
from .config import settings
from .db import engine
from .models import SiteError
from .security import client_ip, require_site_request

log = logging.getLogger("site_app.errors")

EMAIL_QUIET_SECONDS = 600
MOST_OPEN = 500  # new kinds of error stop being recorded beyond this many open ones (a flood, not a bug)
REPORTS_PER_CONNECTION = (600, 20)  # at most 20 reports from one connection in 10 minutes

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
SAME_ERROR_NOISE = re.compile(r"\b\d{3,}\b")  # long numbers (ids, times) don't make a different error

_last_email = 0.0
_reports: dict[str, deque] = {}
_lock = threading.Lock()


def scrub(words: str | None, length: int) -> str | None:
    if not words:
        return None
    words = EMAIL.sub("[email]", words)
    return words if len(words) <= length else words[:length].rstrip() + "…"


def page_only(url: str | None) -> str | None:
    """A page's path, without the site's address, query string or fragment."""
    if not url:
        return None
    path = re.sub(r"^[a-z][a-z0-9+.-]*://[^/]+", "", url.strip(), flags=re.I).split("?")[0].split("#")[0]
    return scrub(path or "/", 300)


def fingerprint(kind: str, message: str, location: str | None) -> str:
    key = f"{kind}\n{SAME_ERROR_NOISE.sub('#', message)}\n{location or ''}"
    return hashlib.sha256(key.encode()).hexdigest()


UPSERT = text("""
with before as (select resolved_at from site_errors where fingerprint = :fingerprint for update)
insert into site_errors (fingerprint, kind, message, location, stack, page, browser)
select :fingerprint, :kind, :message, :location, :stack, :page, :browser
where exists (select 1 from before) or (select count(*) from site_errors where resolved_at is null) < :most
on conflict (fingerprint) do update set
    count = site_errors.count + 1, last_seen = now(), resolved_at = null,
    stack = coalesce(excluded.stack, site_errors.stack), page = coalesce(excluded.page, site_errors.page),
    browser = coalesce(excluded.browser, site_errors.browser)
returning id, (xmax = 0) as is_new, (select resolved_at from before) is not null as came_back
""")


def record(kind: str, message: str, location: str | None = None, stack: str | None = None, page: str | None = None,
           browser: str | None = None) -> None:
    """Adds an error, or counts it again. Never raises: if the database is what's failing, it goes to the log."""
    message = scrub(message, 1000) or "No message"
    location = scrub(location, 300)
    try:
        with engine().begin() as conn:
            row = conn.execute(UPSERT, {
                "fingerprint": fingerprint(kind, message, location), "kind": kind, "message": message,
                "location": location, "stack": scrub(stack, 8000), "page": page_only(page),
                "browser": scrub(browser, 300), "most": MOST_OPEN}).first()
    except Exception:
        log.exception("couldn't record a %s error: %s", kind, message)
        return
    if row is None:
        log.warning("too many open errors: not recording %s error %s", kind, message)
    elif kind == "browser" and (row.is_new or row.came_back):  # server errors email through alerts.failure
        email(row.id, kind, message, location, page_only(page), came_back=row.came_back)


def email(error_id: int, kind: str, message: str, location: str | None, page: str | None, came_back: bool) -> None:
    global _last_email
    s = settings()
    if not s.alert_email:
        return
    with _lock:
        now = time.monotonic()
        if _last_email and now - _last_email < EMAIL_QUIET_SECONDS:
            return
        _last_email = now
    what = "in a visitor’s browser" if kind == "browser" else "in the site app"
    subject = f"{'An error is back' if came_back else 'New error'} {what}: {scrub(message, 80)}"
    body = (f"{'This error was marked fixed, but it has happened again' if came_back else 'A new error happened'} "
            f"{what}.\n\n{message}\n"
            + (f"\nWhere: {location}" if location else "") + (f"\nPage: {page}" if page else "")
            + f"\n\nIn the admin: {s.site_origin}/admin/errors?error={error_id}\n\n"
            f"Any other new errors in the next {EMAIL_QUIET_SECONDS // 60} minutes are in the admin, without an "
            "email each.\n")
    try:
        mail.send(s.alert_email, subject, body, tag="error")
    except Exception:
        log.exception("error email failed: %s", subject)


# ---- server errors -------------------------------------------------------------------------------------------------

def server_error(request: Request, exc: BaseException) -> None:
    log.error("unexpected error on %s %s", request.method, request.url.path, exc_info=exc)
    route = request.scope.get("route")
    where = f"{request.method} {getattr(route, 'path', None) or request.url.path}"
    first_line = (str(exc).strip().splitlines() or [""])[0]
    message = f"{type(exc).__name__}: {first_line}" if first_line else type(exc).__name__
    # the frames only (file, line and code): not the full text of database errors, which can hold what was saved
    frames = "".join(traceback.format_list(traceback.extract_tb(exc.__traceback__)))
    record("server", message, where, f"Traceback (most recent call last):\n{frames}{message}",
           page=request.headers.get("referer"))


# ---- browser errors ------------------------------------------------------------------------------------------------

class BrowserError(BaseModel):
    message: str = Field(max_length=2000)
    source: str | None = Field(None, max_length=2000)  # the script's address
    line: int | None = Field(None, ge=0)
    column: int | None = Field(None, ge=0)
    stack: str | None = Field(None, max_length=20000)
    page: str | None = Field(None, max_length=2000)


router = APIRouter()


def too_many(ip: str | None) -> bool:
    window, most = REPORTS_PER_CONNECTION
    now = time.monotonic()
    with _lock:
        seen = _reports.setdefault(ip or "unknown", deque())
        while seen and now - seen[0] > window:
            seen.popleft()
        if len(seen) >= most:
            return True
        seen.append(now)
        if len(_reports) > 5000:  # forget quiet connections now and then
            for key in [k for k, v in _reports.items() if not v or now - v[-1] > window]:
                _reports.pop(key, None)
    return False


@router.post("/api/errors", status_code=204, dependencies=[Depends(require_site_request)])
def browser_error(data: BrowserError, request: Request):
    """From errors.js. Always 204, so a page never learns more than that it was heard."""
    if not too_many(client_ip(request)):
        source = page_only(data.source)
        location = f"{source}:{data.line}:{data.column}" if source and data.line else source
        record("browser", data.message, location, data.stack, data.page, request.headers.get("user-agent"))
    return Response(status_code=204)


def open_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(SiteError).where(SiteError.resolved_at.is_(None)))
