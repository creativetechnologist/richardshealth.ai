"""The site app's web addresses. Caddy passes /api/* on richardshealth.ai to this app."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from . import account, admin, auth, forum, guard, logs, notify, oauth
from .config import settings
from .db import engine

logs.install()

# No public API docs: this app only serves the site's own pages.
app = FastAPI(title="Richard's Health site app", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(auth.router)
app.include_router(oauth.router)
app.include_router(account.router)
app.include_router(forum.router)
app.include_router(notify.router)
app.include_router(admin.router)


# Errors as {"error": "..."} in plain words, for the site's pages to show as they are.
@app.exception_handler(HTTPException)
def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse({"error": "Something in that request wasn’t right. Please try again."}, status_code=422)


@app.get("/api/health")
def health():
    """For Railway's health check, and for Richard to see what is set up (never the settings themselves)."""
    s = settings()
    setup = {"email": "postmark" if s.postmark_token else ("printed on this Mac" if s.dev else "not set"),
             "exclusion_list": "set" if guard.configured() else "not set",
             **{p.id: "set" if p.switched_on() else "not set" for p in oauth.PROVIDERS.values()},
             "admin": "set" if s.admin_email else "not set",
             "alerts": "set" if s.alert_email else "not set"}
    try:
        with engine().connect() as conn:
            conn.execute(text("select 1"))
    except SQLAlchemyError:
        return JSONResponse({"ok": False, "database": "unreachable", **setup}, status_code=503)
    return {"ok": True, "database": "ok", **setup}
