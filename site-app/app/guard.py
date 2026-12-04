"""The publishing guardrail, for words visitors write: nothing on the publishing exclusion list is published.

Matches the way HealthSync/publish_guard.py does (one term per line, # starts a comment line, capitals ignored,
whole words or phrases only, and a space in a term also matches hyphens and underscores), so the site and the
data refresh agree on what is blocked. Never log or return the terms themselves.
"""
import re
from functools import lru_cache

from .config import settings


class GuardNotConfigured(Exception):
    """The terms aren't set (PUBLISH_EXCLUSIONS on Railway). Refuse to publish rather than publish unchecked."""


@lru_cache(maxsize=4)
def _pattern(text: str):
    terms = {line.strip().lower() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")}
    if not terms:
        return None
    alts = sorted((re.escape(t).replace(r"\ ", r"[\s_-]+") for t in terms), key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(" + "|".join(alts) + r")(?![a-z0-9])", re.I)


def configured() -> bool:
    text = settings().exclusions_text
    return bool(text and _pattern(text))


def matches(text: str) -> bool:
    """True when the text contains a term on the exclusion list. Raises GuardNotConfigured if there are no terms."""
    terms = settings().exclusions_text
    pattern = _pattern(terms) if terms else None
    if pattern is None:
        raise GuardNotConfigured()
    return bool(pattern.search(text or ""))
