#!/usr/bin/env python3
"""Tagged links for richardshealth.ai (18 Dec 2026).

Every link in a post, a bio, an Instagram comment-to-DM reply or a press pitch carries UTM tags, so the admin's
Visitors section shows which channel and which post brought each visit. This builds those links and refuses any
source or medium that isn't on the list, so the reports never split one channel into two spellings.

  python3 tools/utm.py SOURCE MEDIUM CAMPAIGN [CONTENT] [PATH]
  python3 tools/utm.py x social story-so-far 2026-12-18-54kg
  python3 tools/utm.py instagram dm story-so-far 2026-12-18-54kg /hba1c-blood-sugar-diabetes-medicines
  python3 tools/utm.py outreach email press-2026-12 bbc-news /press

From Python: from utm import tag; tag("x", "social", "story-so-far", "2026-12-18-54kg", "/weight-loss-timeline")

Rules: lower case, words joined by hyphens, no spaces. CAMPAIGN is the week's theme (story-so-far, christmas,
new-year, how-i-did-it, data-and-build, the-test, the-result) or press-YYYY-MM for pitches. CONTENT is the post's
date and a short name (2026-12-18-54kg), or the outlet for a pitch. Turn off Buffer's own link tracking and
shortening, or it may add or replace these tags.
"""
import re
import sys
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl

SITE = "https://richardshealth.ai"
# The admin's short links (site-app/app/redirects.py, 19 Dec 2026) check their tags against the same lists: change both.
SOURCES = {"instagram", "x", "threads", "bluesky", "tiktok", "youtube", "linkedin", "reddit", "hackernews", "outreach"}
MEDIUMS = {
    "social": "your own posts",
    "bio": "profile links",
    "dm": "Instagram comment-to-DM replies",
    "email": "press pitches and outreach",
    "share": "readers' share buttons",
    "paid": "the January test ad",
}
THEMES = {"story-so-far", "christmas", "new-year", "how-i-did-it", "data-and-build", "the-test", "the-result"}
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def tag(source, medium, campaign, content=None, path="/"):
    """The site address for path, with the four UTM tags. Raises ValueError for anything off the list."""
    if source not in SOURCES:
        raise ValueError(f"source '{source}' isn't one of: {', '.join(sorted(SOURCES))}")
    if medium not in MEDIUMS:
        raise ValueError(f"medium '{medium}' isn't one of: {', '.join(MEDIUMS)}")
    if not SLUG.match(campaign or ""):
        raise ValueError(f"campaign '{campaign}' should be lower case words joined by hyphens")
    if campaign not in THEMES and not re.fullmatch(r"press-\d{4}-\d{2}", campaign):
        print(f"note: campaign '{campaign}' isn't one of the weekly themes or press-YYYY-MM", file=sys.stderr)
    if content is not None and not SLUG.match(content):
        raise ValueError(f"content '{content}' should be lower case words joined by hyphens, e.g. 2026-12-18-54kg")
    parts = urlsplit(path if path.startswith("http") else SITE + ("" if path.startswith("/") else "/") + path)
    if parts.netloc != urlsplit(SITE).netloc:
        raise ValueError(f"{path} isn't on {SITE}")
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.startswith("utm_")]
    query += [("utm_source", source), ("utm_medium", medium), ("utm_campaign", campaign)]
    if content:
        query.append(("utm_content", content))
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", urlencode(query), parts.fragment))


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 3 or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        sys.exit(0 if args else 1)
    source, medium, campaign, *rest = args
    content = next((a for a in rest if not a.startswith("/") and not a.startswith("http")), None)
    path = next((a for a in rest if a.startswith("/") or a.startswith("http")), "/")
    try:
        print(tag(source, medium, campaign, content, path))
    except ValueError as err:
        sys.exit(f"utm.py: {err}")
