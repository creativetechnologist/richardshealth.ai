"""The audit trail (migrations/versions/0008_audit_trail.py): every change to every table, recorded by the database."""
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError

from tests.conftest import FROM_SITE, clear_audit_log


def entries(engine, where="true", **params):
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(text(f"select * from audit_log where {where} order by id"), params)]


@pytest.fixture
def clean(engine):
    yield engine
    with engine.begin() as conn:
        conn.execute(text("drop table if exists made_later"))
        conn.execute(text("truncate users, login_links restart identity cascade"))
        clear_audit_log(conn)


def triggered_tables(conn):
    return set(conn.execute(text("select c.relname from pg_trigger t join pg_class c on c.oid = t.tgrelid "
                                 "where t.tgname = 'audit'")).scalars())


def test_every_table_is_audited_except_the_log_itself_visits_and_redirect_uses(engine):
    tables = set(inspect(engine).get_table_names())
    with engine.connect() as conn:
        assert triggered_tables(conn) == tables - {"audit_log", "visits", "redirect_uses"}
        for t in ("visits", "redirect_uses"):  # and it stays that way
            assert conn.execute(text(f"select audit_attach('{t}')")).scalar() is False


def test_a_table_made_later_is_audited_straight_away(clean):
    with clean.begin() as conn:
        conn.execute(text("create table made_later (id int primary key, note text)"))
        assert "made_later" in triggered_tables(conn)
        conn.execute(text("insert into made_later values (1, 'hello')"))
    assert [(e["table_name"], e["action"], e["row_id"], e["new_data"]) for e in entries(clean, "table_name = 'made_later'")] \
        == [("made_later", "INSERT", "1", {"id": 1, "note": "hello"})]


def test_tables_missed_by_the_event_trigger_are_covered_when_the_migrations_run(clean):
    with clean.begin() as conn:
        conn.execute(text("alter event trigger audit_new_tables disable"))
        try:
            conn.execute(text("create table made_later (id int primary key)"))
            assert "made_later" not in triggered_tables(conn)
            assert conn.execute(text("select audit_attach_all()")).scalar() == 1
            assert "made_later" in triggered_tables(conn)
        finally:
            conn.execute(text("alter event trigger audit_new_tables enable"))


def test_adding_changing_and_deleting_are_recorded(clean):
    with clean.begin() as conn:
        eid = conn.execute(text("insert into site_errors (fingerprint, kind, message) values ('f', 'browser', 'Oops') "
                                "returning id")).scalar()
        conn.execute(text("update site_errors set count = 2 where id = :e"), {"e": eid})
        conn.execute(text("update site_errors set count = 2 where id = :e"), {"e": eid})  # no real change
        conn.execute(text("delete from site_errors where id = :e"), {"e": eid})
    found = entries(clean, "table_name = 'site_errors'")
    assert [e["action"] for e in found] == ["INSERT", "UPDATE", "DELETE"]
    added, changed, deleted = found
    assert added["row_id"] == str(eid) and added["new_data"]["message"] == "Oops" and added["old_data"] is None
    assert changed["changed"] == ["count"] and changed["old_data"] == {"count": 1} and changed["new_data"] == {"count": 2}
    assert deleted["old_data"]["count"] == 2 and deleted["new_data"] is None
    assert changed["source"].startswith("database: ")  # not through the site app
    with clean.begin() as conn:
        conn.execute(text("truncate site_errors"))
    assert entries(clean, "action = 'TRUNCATE'")[0]["table_name"] == "site_errors"


def test_a_persons_rows_are_marked_as_theirs(clean):
    with clean.begin() as conn:
        uid = conn.execute(text("insert into users (email) values ('anna@example.com') returning id")).scalar()
        conn.execute(text("insert into sessions (user_id, token_hash, expires_at) values (:u, 'x', now())"), {"u": uid})
    found = entries(clean)
    assert [(e["table_name"], e["user_id"]) for e in found] == [("users", uid), ("sessions", uid)]


def test_secrets_and_search_columns_are_left_out(clean):
    with clean.begin() as conn:
        conn.execute(text("insert into users (email) values ('anna@example.com')"))
        conn.execute(text("insert into login_links (email, token_hash, expires_at) values ('anna@example.com', 'abc', now())"))
    user = entries(clean, "table_name = 'users'")[0]["new_data"]
    assert user["unsubscribe_token"] == "(hidden)"
    link = entries(clean, "table_name = 'login_links'")[0]["new_data"]
    assert link["token_hash"] == "(hidden)" and link["browser_hash"] is None
    with clean.connect() as conn:
        b = conn.execute(text("select id from boards limit 1")).scalar()
    with clean.begin() as conn:
        uid = conn.execute(text("select id from users")).scalar()
        conn.execute(text("insert into topics (board_id, user_id, title, slug) values (:b, :u, 'Hi', 'hi')"), {"b": b, "u": uid})
    assert "search" not in entries(clean, "table_name = 'topics'")[0]["new_data"]


def test_the_log_can_only_be_added_to(clean):
    with clean.begin() as conn:
        conn.execute(text("insert into users (email) values ('anna@example.com')"))
    for sql in ("update audit_log set source = 'me'", "delete from audit_log", "truncate audit_log"):
        with pytest.raises(DBAPIError, match="can only be added to"):
            with clean.begin() as conn:
                conn.execute(text(sql))
    assert len(entries(clean)) == 1


def test_the_site_app_records_who_and_where(client, sent, engine):
    from tests.helpers import sign_in
    sign_in(client, sent)
    assert client.patch("/api/me", json={"display_name": "Anna"}, headers=FROM_SITE).status_code == 200
    uid = entries(engine, "table_name = 'users' and action = 'INSERT'")[0]["row_id"]
    named = entries(engine, "table_name = 'users' and changed = array['display_name']")
    assert len(named) == 1
    assert named[0]["actor_id"] == int(uid) and named[0]["source"] == "PATCH /api/me"
    # signing in: the link used, then the session started by the person signing in
    session = entries(engine, "table_name = 'sessions' and action = 'INSERT'")[0]
    assert session["actor_id"] == int(uid) and session["source"].startswith("POST /api/auth/")


def test_deleting_an_account_wipes_what_the_log_holds_from_it(client, sent, engine, person):
    from tests.helpers import sign_in
    ben = person("ben@example.com", "Ben")
    sign_in(client, sent)
    client.patch("/api/me", json={"display_name": "Anna"}, headers=FROM_SITE)
    assert client.request("DELETE", "/api/me", json={"confirm": True}, headers=FROM_SITE).status_code == 200
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from audit_log where old_data::text like '%anna%' "
                                 "or new_data::text like '%anna%' or old_data::text like '%Anna%' "
                                 "or new_data::text like '%Anna%'")).scalar() == 0
        wiped = conn.execute(text("select distinct table_name from audit_log where forgotten_at is not null")).scalars().all()
        assert {"users", "sessions", "login_links"} <= set(wiped)
        # what happened, and when, is still there
        assert conn.execute(text("select count(*) from audit_log where table_name = 'users' and action = 'DELETE'")).scalar() == 1
        # Ben's rows are untouched
        assert conn.execute(text("select count(*) from audit_log where new_data ->> 'display_name' = 'Ben'")).scalar() == 1
    assert ben.get("/api/me").json()["display_name"] == "Ben"


def test_the_admin_can_search_it(admin, person, engine):
    anna = person("anna@example.com", "Anna")
    anna.patch("/api/me", json={"reply_emails": False}, headers=FROM_SITE)
    data = admin.get("/api/admin/audit").json()
    assert "users" in data["tables"] and "audit_log" not in data["tables"]
    assert data["entries"][0]["id"] > data["entries"][-1]["id"]  # newest first
    found = admin.get("/api/admin/audit", params={"table": "users", "action": "UPDATE", "q": "reply_emails"}).json()["entries"]
    assert len(found) == 1 and found[0]["old"] == {"reply_emails": True} and found[0]["new"] == {"reply_emails": False}
    assert found[0]["actor"] == "Anna"
    assert admin.get("/api/admin/audit", params={"q": "Anna"}).json()["entries"]
    assert admin.get("/api/admin/audit", params={"q": "nothing-like-this"}).json()["entries"] == []
    assert admin.get("/api/admin/audit", params={"action": "BOGUS"}).status_code == 422
    uid = found[0]["actor_id"]
    mine = admin.get("/api/admin/audit", params={"person": uid}).json()["entries"]
    assert mine and all(uid in (e["actor_id"], e["user_id"]) for e in mine)
    assert anna.get("/api/admin/audit").status_code == 401
