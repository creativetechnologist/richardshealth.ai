from datetime import timedelta

import pytest
from sqlalchemy import text

from app import forum
from tests.conftest import FROM_SITE

REAL_POST_LIMITS, REAL_TOPIC_LIMITS, REAL_REPORT_LIMITS = forum.POST_LIMITS, forum.TOPIC_LIMITS, forum.REPORT_LIMITS


@pytest.fixture(autouse=True)
def quick_posting(monkeypatch):
    """Tests post faster than people are allowed to; the real limits have tests of their own."""
    monkeypatch.setattr(forum, "POST_LIMITS", [(timedelta(days=1), 1000)])
    monkeypatch.setattr(forum, "TOPIC_LIMITS", [(timedelta(days=1), 1000)])


def start_topic(c, board="site", title="Love the charts", body="The weight chart is brilliant.", **extra):
    return c.post(f"/api/boards/{board}/topics", json={"title": title, "body": body, **extra}, headers=FROM_SITE)


def reply(c, topic_id, body="Me too", **extra):
    return c.post(f"/api/topics/{topic_id}/posts", json={"body": body, **extra}, headers=FROM_SITE)


def read_topic(c, url):
    board, slug = url.split("/")[2:4]
    return c.get(f"/api/boards/{board}/topics/{slug}")


def sql(engine, statement, **params):
    with engine.begin() as conn:
        return conn.execute(text(statement), params)
