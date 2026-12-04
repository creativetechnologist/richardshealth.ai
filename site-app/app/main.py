"""The site app's web addresses. Caddy passes /api/* on richardshealth.ai to this app."""
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .db import engine

# No public API docs: this app only serves the site's own pages.
app = FastAPI(title="Richard's Health site app", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/api/health")
def health():
    """For Railway's health check: the app is up and can reach its database."""
    try:
        with engine().connect() as conn:
            conn.execute(text("select 1"))
    except SQLAlchemyError:
        return JSONResponse({"ok": False, "database": "unreachable"}, status_code=503)
    return {"ok": True, "database": "ok"}
