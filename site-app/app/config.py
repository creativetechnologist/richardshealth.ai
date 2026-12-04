"""Settings, read from environment variables (Railway variables on the hosted site)."""
import os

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
