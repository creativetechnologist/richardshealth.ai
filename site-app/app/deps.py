"""Who is signed in: the sign-in cookie, and the sessions table behind it."""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db, set_actor
from .models import User, UserSession
from .security import hash_token, new_token

COOKIE = "hd_session"
SESSION_DAYS = 30
ADMIN_HOURS = 12  # an admin session (Google sign-in with the admin's account) lasts 12 hours, not 30 days
SEEN_EVERY = timedelta(minutes=10)  # how often last_used_at is brought up to date


def now() -> datetime:
    return datetime.now(timezone.utc)


def start_session(db: Session, user: User, response: Response, admin: bool = False) -> None:
    token = new_token()
    set_actor(db, user.id)  # the audit trail: what follows is this person's doing
    length = timedelta(hours=ADMIN_HOURS) if admin else timedelta(days=SESSION_DAYS)
    db.add(UserSession(user_id=user.id, token_hash=hash_token(token), is_admin=admin, expires_at=now() + length))
    user.last_seen_at = now()
    response.set_cookie(COOKIE, token, max_age=int(length.total_seconds()), httponly=True,
                        secure=settings().cookie_secure, samesite="lax", path="/")


def end_session(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/", httponly=True, secure=settings().cookie_secure, samesite="lax")


def current_session(request: Request, db: Session = Depends(get_db)) -> UserSession | None:
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 100:
        return None
    s = db.scalars(select(UserSession).where(UserSession.token_hash == hash_token(token),
                                             UserSession.expires_at > func.now())).first()
    if s:
        set_actor(db, s.user_id)  # the audit trail records changes in this request as theirs
    if s and (s.last_used_at is None or now() - s.last_used_at > SEEN_EVERY):
        s.last_used_at = now()
        db.commit()
    return s


def current_user(s: UserSession | None = Depends(current_session), db: Session = Depends(get_db)) -> User | None:
    return db.get(User, s.user_id) if s else None


def require_user(user: User | None = Depends(current_user)) -> User:
    if user is None:
        raise HTTPException(401, "Please sign in.")
    return user


def is_admin_session(s: UserSession | None, user: User | None) -> bool:
    """An admin session (from signing in with Google), for the account named in ADMIN_EMAIL, and still allowed."""
    admin_email = settings().admin_email
    return bool(s and user and s.is_admin and user.is_admin and admin_email and user.email == admin_email
                and not user.banned_at)
