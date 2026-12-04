"""The database connection."""
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from .config import database_url


@lru_cache(maxsize=1)
def engine() -> Engine:
    # pool_pre_ping: a connection dropped while idle (a database restart, say) is replaced instead of failing a request
    return create_engine(database_url(), pool_pre_ping=True, pool_size=5, max_overflow=5)


def get_db():
    """One database session per request."""
    with Session(engine(), expire_on_commit=False) as db:
        yield db
