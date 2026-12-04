"""The rules the database itself enforces, whatever the app's code does."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def add_user(conn, email, name=None):
    return conn.execute(text("insert into users (email, display_name) values (:e, :n) returning id"),
                        {"e": email, "n": name}).scalar()


def add_topic(conn, user_id, title="Love the charts", status="live"):
    board = conn.execute(text("select id from boards where slug = 'site'")).scalar()
    return conn.execute(text("insert into topics (board_id, user_id, title, slug, status) "
                             "values (:b, :u, :t, :s, :st) returning id"),
                        {"b": board, "u": user_id, "t": title, "s": title.lower().replace(" ", "-"), "st": status}).scalar()


def add_post(conn, topic_id, user_id, body):
    return conn.execute(text("insert into posts (topic_id, user_id, body) values (:t, :u, :b) returning id"),
                        {"t": topic_id, "u": user_id, "b": body}).scalar()


def fails(conn, sql, params=None):
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            conn.execute(text(sql), params or {})


def test_email_must_be_stored_in_lower_case(conn):
    fails(conn, "insert into users (email) values ('Anna@Example.com')")


def test_one_account_per_email(conn):
    add_user(conn, "anna@example.com")
    fails(conn, "insert into users (email) values ('anna@example.com')")


def test_display_names_are_unique_whatever_the_capitals(conn):
    add_user(conn, "anna@example.com", "Anna")
    fails(conn, "insert into users (email, display_name) values ('b@example.com', 'ANNA')")


def test_post_status_must_be_live_held_or_hidden(conn):
    u = add_user(conn, "anna@example.com")
    t = add_topic(conn, u)
    fails(conn, "insert into posts (topic_id, user_id, body, status) values (:t, :u, 'Hi', 'secret')", {"t": t, "u": u})


def test_empty_posts_are_refused(conn):
    u = add_user(conn, "anna@example.com")
    t = add_topic(conn, u)
    fails(conn, "insert into posts (topic_id, user_id, body) values (:t, :u, '')", {"t": t, "u": u})


def test_one_like_per_person_per_post(conn):
    u = add_user(conn, "anna@example.com")
    p = add_post(conn, add_topic(conn, u), u, "Great site")
    conn.execute(text("insert into likes (user_id, post_id) values (:u, :p)"), {"u": u, "p": p})
    fails(conn, "insert into likes (user_id, post_id) values (:u, :p)", {"u": u, "p": p})


def test_only_known_sign_in_providers(conn):
    u = add_user(conn, "anna@example.com")
    fails(conn, "insert into identities (user_id, provider, subject) values (:u, 'instagram', '1')", {"u": u})


def test_search_finds_posts_by_word(conn):
    u = add_user(conn, "anna@example.com")
    t = add_topic(conn, u, "How do you sync the Oura ring")
    add_post(conn, t, u, "My HbA1c came down after walking more")
    add_post(conn, t, u, "The charts load quickly")
    found = conn.execute(text("select body from posts where search @@ plainto_tsquery('english', 'walk')")).scalars().all()
    assert found == ["My HbA1c came down after walking more"]
    topics = conn.execute(text("select title from topics where search @@ plainto_tsquery('english', 'syncing')")).scalars().all()
    assert topics == ["How do you sync the Oura ring"]


def test_deleting_an_account_removes_its_posts_but_keeps_topics_others_replied_to(conn):
    anna = add_user(conn, "anna@example.com", "Anna")
    ben = add_user(conn, "ben@example.com", "Ben")
    t = add_topic(conn, anna)
    add_post(conn, t, anna, "Love the charts")
    add_post(conn, t, ben, "Me too")
    conn.execute(text("delete from users where id = :u"), {"u": anna})
    assert conn.execute(text("select user_id from topics where id = :t"), {"t": t}).scalar() is None
    assert conn.execute(text("select body from posts where topic_id = :t"), {"t": t}).scalars().all() == ["Me too"]
