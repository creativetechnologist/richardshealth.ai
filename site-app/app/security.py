"""Tokens, and checks that a request really comes from the site's own pages."""
import hashlib
import secrets

from fastapi import HTTPException, Request

from .config import settings

# The site's scripts send this header with every change (POST, PATCH, DELETE). Another website can't add a custom
# header to a request to this site without the browser asking first, and this app never says yes.
REQUESTED_WITH = "richardshealth"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Only this goes in the database, so a copy of the database can't be used to sign in."""
    return hashlib.sha256(token.encode()).hexdigest()


def same_origin(request: Request) -> bool:
    """The browser says the request came from a page on this site."""
    origin = request.headers.get("origin")
    if origin:
        return origin.rstrip("/") == settings().site_origin
    referer = request.headers.get("referer") or ""
    return referer == settings().site_origin or referer.startswith(settings().site_origin + "/")


def require_site_request(request: Request):
    """For changes made from the site's pages by script."""
    if request.headers.get("x-requested-with") != REQUESTED_WITH or not same_origin(request):
        raise HTTPException(403, "This request didn't come from the site.")


def client_ip(request: Request) -> str | None:
    """The visitor's address. Caddy sets X-Client-IP; the app isn't reachable except through Caddy (or serve.py)."""
    return request.headers.get("x-client-ip") or (request.client.host if request.client else None)
