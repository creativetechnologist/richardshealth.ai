"""The site app's web addresses. Caddy passes /api/* on richardshealth.ai to this app."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from . import account, admin, alerts, auth, errors, forum, guard, logs, newsletter, notify, oauth, redirects, visits
from .config import settings
from .db import engine, request_source

logs.install()

# No public API docs: this app only serves the site's own pages.
app = FastAPI(title="Richard's Health site app", docs_url=None, redoc_url=None, openapi_url=None)


class AuditSource:
    """Tells the audit trail which address made each change ("PATCH /api/me"), without its query, which can hold
    tokens (logs.tidy keeps only the page number)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        token = request_source.set(f"{scope['method']} {logs.tidy(scope['path'])}"[:300])
        try:
            await self.app(scope, receive, send)
        finally:
            request_source.reset(token)


app.add_middleware(AuditSource)
app.include_router(auth.router)
app.include_router(oauth.router)
app.include_router(account.router)
app.include_router(forum.router)
app.include_router(notify.router)
app.include_router(admin.router)
app.include_router(errors.router)
app.include_router(visits.router)
app.include_router(newsletter.router)
app.include_router(redirects.router)


# Errors as {"error": "..."} in plain words, for the site's pages to show as they are.
@app.exception_handler(HTTPException)
def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse({"error": "Something in that request wasn’t right. Please try again."}, status_code=422)


# Anything unexpected: recorded for the admin's Errors section (errors.py), an email to Richard (alerts.py, at most
# one per kind every 10 minutes, with the path but not its query, which can hold tokens), and a plain answer.
@app.exception_handler(Exception)
def unexpected_error(request: Request, exc: Exception):
    errors.server_error(request, exc)
    route = getattr(request.scope.get("route"), "path", None) or logs.tidy(request.url.path)
    alerts.failure("an unexpected error", f"{request.method} {logs.tidy(request.url.path)} failed with "
                   f"{type(exc).__name__}. The person saw “Something went wrong”.\n\n"
                   f"In the admin: {settings().site_origin}/admin/errors",
                   kind=f"error-{request.method}-{route}-{type(exc).__name__}")
    return JSONResponse({"error": "Something went wrong on our side. Please try again."}, status_code=500)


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
