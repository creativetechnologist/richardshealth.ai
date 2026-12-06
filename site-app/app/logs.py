"""Keep secrets and personal details out of the access log, which Railway keeps.

Query strings can carry sign-in codes (OAuth callbacks), email sign-in and reply-email tokens, a Google account's
domain and what people search for. The log keeps the path and only the page number.
"""
import logging
from urllib.parse import parse_qsl, urlencode

KEEP = {"page"}


def tidy(path: str) -> str:
    base, sep, query = path.partition("?")
    if not sep:
        return path
    kept = [(k, v) for k, v in parse_qsl(query, keep_blank_values=True) if k in KEEP]
    return f"{base}?{urlencode(kept)}" if kept else base


class TidyAccessLog(logging.Filter):
    """Uvicorn's access records have args (client, method, path, http version, status)."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], tidy(args[2]), *args[3:])
        return True


def install() -> None:
    log = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, TidyAccessLog) for f in log.filters):
        log.addFilter(TidyAccessLog())
