"""Settings, read from environment variables (Railway variables on the hosted site, dev.sh on Richard's Mac).

On Railway (site-app service):
  DATABASE_URL            ${{Postgres.DATABASE_URL}}
  PORT                    8080
  POSTMARK_SERVER_TOKEN   from Postmark: Servers > (the server) > API Tokens
  PUBLISH_EXCLUSIONS      the contents of publish_exclusions.txt, one term per line (never committed to the repo)
  GOOGLE_CLIENT_ID        from Google Cloud: APIs & Services > Credentials > the site's OAuth client
  GOOGLE_CLIENT_SECRET    from the same place
  ADMIN_EMAIL             the Google account that can use the site admin at /admin (with 2-Step Verification on)
Optional:
  ALERT_EMAIL             where alerts about new comments, reports and held posts go; default ADMIN_EMAIL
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
    google_client_id: str | None
    google_client_secret: str | None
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
        google_client_id=os.environ.get("GOOGLE_CLIENT_ID", "").strip() or None,
        google_client_secret=os.environ.get("GOOGLE_CLIENT_SECRET", "").strip() or None,
        admin_email=admin_email,
        alert_email=os.environ.get("ALERT_EMAIL", "").strip() or admin_email,
    )
