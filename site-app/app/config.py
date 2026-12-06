"""Settings, read from environment variables (Railway variables on the hosted site, dev.sh on Richard's Mac).

On Railway (site-app service):
  DATABASE_URL            ${{Postgres.DATABASE_URL}}
  PORT                    8080
  POSTMARK_SERVER_TOKEN   from Postmark: Servers > (the server) > API Tokens
  PUBLISH_EXCLUSIONS      the contents of publish_exclusions.txt, one term per line (never committed to the repo)
  GOOGLE_CLIENT_ID        from Google Cloud: Google Auth Platform > Clients > the site's web client
  GOOGLE_CLIENT_SECRET    from the same place
  ADMIN_EMAIL             the Google account that can use the site admin at /admin (with 2-Step Verification on)
Optional, each pair switches on one more way to sign in (site-app/README.md says where they come from):
  MICROSOFT_CLIENT_ID, MICROSOFT_CLIENT_SECRET
  LINKEDIN_CLIENT_ID, LINKEDIN_CLIENT_SECRET
  FACEBOOK_CLIENT_ID, FACEBOOK_CLIENT_SECRET   (Facebook calls them the App ID and App secret)
  ALERT_EMAIL             where alerts go (new comments, reports, held posts, sign-ups, likes, edits, account
                          changes and failures: app/notify.py, app/alerts.py); default ADMIN_EMAIL
  SITE_ORIGIN             default https://richardshealth.ai
  MAIL_FROM               default Richard's Health <hello@richardshealth.ai>
"""
import os
from dataclasses import dataclass

# On this Mac the app uses the local PostgreSQL (Postgres.app). On Railway, DATABASE_URL comes from the database.
LOCAL_DATABASE_URL = "postgresql+psycopg://localhost/richardshealth_dev"


def sqlalchemy_url(url: str) -> str:
    """Railway gives postgresql://... (or postgres://...). SQLAlchemy needs the driver named: postgresql+psycopg://..."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def database_url() -> str:
    return sqlalchemy_url(os.environ.get("DATABASE_URL") or LOCAL_DATABASE_URL)


# the ways to sign in besides an email link, as the site names them (app/oauth.py)
SIGN_IN_PROVIDERS = {"google": "Google", "microsoft": "Microsoft", "linkedin": "LinkedIn", "facebook": "Facebook"}


def _text(name: str) -> str | None:
    return os.environ.get(name, "").strip() or None


def _flag(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    dev: bool                    # Richard's Mac: sign-in links are printed instead of emailed
    site_origin: str             # where the site is, for links in emails and checking where requests come from
    cookie_secure: bool          # the sign-in cookie is only sent over HTTPS
    mail_from: str
    postmark_token: str | None
    exclusions_text: str | None  # the publishing exclusion terms, or None when not set
    sign_in: dict                # provider -> (client id, client secret), either None when not set
    admin_email: str | None      # in lower case
    alert_email: str | None


def settings() -> Settings:
    dev = _flag("SITE_APP_DEV", False)
    exclusions = os.environ.get("PUBLISH_EXCLUSIONS")
    path = os.environ.get("PUBLISH_EXCLUSIONS_FILE")
    if exclusions is None and path:
        try:
            with open(path, encoding="utf-8") as f:
                exclusions = f.read()
        except OSError:
            exclusions = None
    admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower() or None
    return Settings(
        dev=dev,
        site_origin=(os.environ.get("SITE_ORIGIN") or ("http://localhost:8000" if dev else "https://richardshealth.ai")).rstrip("/"),
        cookie_secure=_flag("COOKIE_SECURE", not dev),
        mail_from=os.environ.get("MAIL_FROM") or "Richard’s Health <hello@richardshealth.ai>",
        postmark_token=os.environ.get("POSTMARK_SERVER_TOKEN") or None,
        exclusions_text=exclusions,
        sign_in={p: (_text(f"{p.upper()}_CLIENT_ID"), _text(f"{p.upper()}_CLIENT_SECRET")) for p in SIGN_IN_PROVIDERS},
        admin_email=admin_email,
        alert_email=os.environ.get("ALERT_EMAIL", "").strip() or admin_email,
    )
