"""The database connection, and telling the audit trail who made each change and from where.

The database records every change itself (migrations/versions/0008_audit_trail.py). At the start of each
transaction the site app passes it two settings, which last only for that transaction: audit.actor_id, the account
signed in (set by deps.py once it knows), and audit.source, the address being answered ("PATCH /api/me").
"""
from contextvars import ContextVar
from functools import lru_cache

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import database_url

# the request being answered, set by AuditSource in main.py
request_source: ContextVar[str | None] = ContextVar("request_source", default=None)

SET_AUDIT = text("select set_config('audit.actor_id', :actor, true), set_config('audit.source', :source, true)")


@lru_cache(maxsize=1)
def engine() -> Engine:
    # pool_pre_ping: a connection dropped while idle (a database restart, say) is replaced instead of failing a request
    return create_engine(database_url(), pool_pre_ping=True, pool_size=5, max_overflow=5)


def _audit_settings(db: Session) -> dict:
    actor = db.info.get("actor_id")
    return {"actor": str(actor) if actor else "", "source": db.info.get("source") or request_source.get() or "site app"}


@event.listens_for(Session, "after_begin")
def _tell_the_audit_trail(session: Session, transaction, connection) -> None:
    connection.execute(SET_AUDIT, _audit_settings(session))


def set_actor(db: Session, user_id: int | None) -> None:
    """From now on, changes in this session are recorded as made by this account (this transaction and later ones)."""
    if db.info.get("actor_id") == user_id:
        return
    db.info["actor_id"] = user_id
    if db.in_transaction():
        db.execute(SET_AUDIT, _audit_settings(db))


def get_db():
    """One database session per request."""
    with Session(engine(), expire_on_commit=False, info={"source": request_source.get()}) as db:
        yield db
