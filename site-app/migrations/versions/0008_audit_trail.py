"""Audit trail: every insert, change and deletion in every table, kept in audit_log for the admin's Audit trail section.

The database records the changes itself, with a trigger on each table, so nothing that writes to it (the site app,
a migration, someone in psql) can skip it. New tables are covered as soon as they are made (an event trigger), and
again each time the migrations run (audit_attach_all() in migrations/env.py), in case the event trigger couldn't be
made because the database user isn't a superuser.

What a row holds:
  - table_name, action (INSERT, UPDATE, DELETE or TRUNCATE), row_id (the primary key, as text) and when.
  - For an insert, the new row; for a deletion, the old row; for a change, only the columns that changed, before
    and after. Columns worked out from others (the search columns) are left out.
  - Secrets are never copied: a column whose name has token, hash, secret, nonce, verifier or password in it shows
    as "(hidden)", so the log can say it changed without holding it.
  - actor_id: the account signed in when the change was made (set by the site app, app/db.py), and source: the site
    app's address that made it, "migration", or the database user and program for anything else.
  - user_id: whose row it is (users.id, or the row's user_id or reporter_id), so deleting an account can forget it.

Only adding is allowed: changing or deleting entries is refused, except when an account is deleted. Then, as the
privacy policy promises, everything the log holds from that account's rows is wiped at the end of the deletion
(audit_forget_user), leaving only what kind of change was made, to which table and row, and when.

Revision ID: 0008
Revises: 0007
Created: 2026-12-06 21:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


FUNCTIONS = r"""
-- who and what made the change, as the site app sets it for each transaction (app/db.py)
create function audit_actor() returns bigint language sql stable as $$
  select nullif(current_setting('audit.actor_id', true), '')::bigint
$$;

create function audit_source() returns text language sql stable as $$
  select coalesce(nullif(current_setting('audit.source', true), ''),
                  'database: ' || session_user || coalesce(', ' || nullif(current_setting('application_name', true), ''), ''))
$$;

-- secrets show as "(hidden)": the log says they changed, never what they are
create function audit_hide(data jsonb) returns jsonb language sql immutable as $$
  select jsonb_object_agg(key, case when key ~ '(token|hash|secret|nonce|verifier|password)' and value <> 'null'::jsonb
                                    then to_jsonb('(hidden)'::text) else value end)
  from jsonb_each(data)
$$;

create function audit_row() returns trigger language plpgsql as $$
declare
  skip text[];
  o jsonb;
  n jsonb;
  whole jsonb;
  changed text[];
  pk text;
  owner bigint;
begin
  if TG_OP = 'TRUNCATE' then
    insert into audit_log (table_name, action, actor_id, source) values (TG_TABLE_NAME, 'TRUNCATE', audit_actor(), audit_source());
    return null;
  end if;
  -- generated columns (the search columns) are worked out from the others, so they're left out
  select coalesce(array_agg(attname::text), '{}') into skip
    from pg_attribute where attrelid = TG_RELID and attnum > 0 and not attisdropped and attgenerated <> '';
  if TG_OP <> 'INSERT' then o := to_jsonb(OLD) - skip; end if;
  if TG_OP <> 'DELETE' then n := to_jsonb(NEW) - skip; end if;
  whole := coalesce(n, o);
  if TG_OP = 'UPDATE' then
    select array_agg(key order by key) into changed from jsonb_each(n) e where e.value is distinct from o -> e.key;
    if changed is null then return null; end if;  -- saved without any real change
  end if;
  -- the primary key, as text: "12", or "user_id=3, post_id=5" for a key of more than one column
  select case when count(*) = 1 then max(whole ->> a.attname)
              else string_agg(a.attname || '=' || coalesce(whole ->> a.attname, ''), ', ' order by array_position(i.indkey::int2[], a.attnum)) end
    into pk
    from pg_index i join pg_attribute a on a.attrelid = i.indrelid and a.attnum = any(i.indkey)
    where i.indrelid = TG_RELID and i.indisprimary;
  -- whose row it is, so deleting an account can forget it
  if TG_TABLE_NAME = 'users' then
    owner := (whole ->> 'id')::bigint;
  else
    owner := coalesce(n ->> 'user_id', o ->> 'user_id', n ->> 'reporter_id', o ->> 'reporter_id')::bigint;
  end if;
  if TG_OP = 'UPDATE' then
    o := (select jsonb_object_agg(key, value) from jsonb_each(o) where key = any(changed));
    n := (select jsonb_object_agg(key, value) from jsonb_each(n) where key = any(changed));
  end if;
  insert into audit_log (table_name, action, row_id, user_id, actor_id, source, changed, old_data, new_data)
  values (TG_TABLE_NAME, TG_OP, pk, owner, audit_actor(), audit_source(), changed, audit_hide(o), audit_hide(n));
  return null;
end
$$;

-- puts the audit triggers on one table (if they aren't there already)
create function audit_attach(tbl regclass) returns boolean language plpgsql as $$
begin
  if exists (select 1 from pg_trigger where tgrelid = tbl and tgname = 'audit') then
    return false;
  end if;
  execute format('create trigger audit after insert or update or delete on %s for each row execute function audit_row()', tbl);
  execute format('create trigger audit_truncate after truncate on %s for each statement execute function audit_row()', tbl);
  return true;
end
$$;

-- puts them on every table that hasn't got them: run by the migrations each time (migrations/env.py)
create function audit_attach_all() returns integer language plpgsql as $$
declare
  t regclass;
  added integer := 0;
begin
  for t in select c.oid from pg_class c join pg_namespace s on s.oid = c.relnamespace
           where s.nspname = current_schema() and c.relkind in ('r', 'p') and c.relname <> 'audit_log' and not c.relispartition
  loop
    if audit_attach(t) then added := added + 1; end if;
  end loop;
  return added;
end
$$;

-- a table made later is covered the moment it is made
create function audit_new_tables() returns event_trigger language plpgsql as $$
declare
  r record;
begin
  for r in select * from pg_event_trigger_ddl_commands()
           where object_type = 'table' and schema_name = current_schema()
  loop
    if (select relname from pg_class where oid = r.objid) <> 'audit_log' then
      perform audit_attach(r.objid::regclass);
    end if;
  end loop;
end
$$;

-- the log can only be added to, except when an account is deleted (audit_forget_user)
create function audit_log_guard() returns trigger language plpgsql as $$
begin
  if coalesce(current_setting('audit.forgetting', true), '') <> 'on' then
    raise exception 'The audit log can only be added to.';
  end if;
  return case when TG_OP = 'DELETE' then OLD else NEW end;
end
$$;

-- deleting an account wipes what the log holds from its rows, once everything else in the deletion has happened
create function audit_forget_user() returns trigger language plpgsql as $$
begin
  perform set_config('audit.forgetting', 'on', true);
  update audit_log set old_data = null, new_data = null, forgotten_at = now()
   where forgotten_at is null
     and (user_id = OLD.id
          or (table_name = 'login_links' and (old_data ->> 'email' = OLD.email or new_data ->> 'email' = OLD.email)));
  perform set_config('audit.forgetting', 'off', true);
  return null;
end
$$;
"""


def upgrade():
    op.create_table('audit_log',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('table_name', sa.String(length=63), nullable=False),
    sa.Column('action', sa.String(length=8), nullable=False),
    sa.Column('row_id', sa.String(length=300), nullable=True),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('actor_id', sa.BigInteger(), nullable=True),
    sa.Column('source', sa.String(length=300), nullable=True),
    sa.Column('changed', postgresql.ARRAY(sa.Text()), nullable=True),
    sa.Column('old_data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('new_data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('forgotten_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("action in ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')", name=op.f('ck_audit_log_action')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_log'))
    )
    op.create_index('ix_audit_log_at', 'audit_log', ['at'], unique=False)
    op.create_index('ix_audit_log_table_row', 'audit_log', ['table_name', 'row_id'], unique=False)
    op.create_index(op.f('ix_audit_log_user_id'), 'audit_log', ['user_id'], unique=False)
    op.create_index(op.f('ix_audit_log_actor_id'), 'audit_log', ['actor_id'], unique=False)

    op.execute(FUNCTIONS)
    op.execute("create trigger audit_log_guard before update or delete on audit_log "
               "for each row execute function audit_log_guard()")
    op.execute("create trigger audit_log_guard_truncate before truncate on audit_log "
               "for each statement execute function audit_log_guard()")
    op.execute("create constraint trigger audit_forget after delete on users deferrable initially deferred "
               "for each row execute function audit_forget_user()")
    op.execute("select audit_attach_all()")
    # Event triggers need a superuser (Railway's postgres user and Postgres.app's are). Without one, new tables are
    # still covered when the migrations next run.
    op.execute("""
    do $$
    begin
      drop event trigger if exists audit_new_tables;
      create event trigger audit_new_tables on ddl_command_end
        when tag in ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO') execute function audit_new_tables();
    exception when insufficient_privilege then
      raise notice 'No event trigger (needs a superuser): new tables are covered when the migrations run.';
    end
    $$
    """)


def downgrade():
    op.execute("drop event trigger if exists audit_new_tables")
    op.execute("drop trigger if exists audit_forget on users")
    # dropping audit_row takes the audit triggers off every table with it
    op.execute("drop function audit_row() cascade")
    op.drop_table('audit_log')
    for f in ("audit_new_tables()", "audit_attach_all()", "audit_attach(regclass)", "audit_log_guard()",
              "audit_forget_user()", "audit_hide(jsonb)", "audit_source()", "audit_actor()"):
        op.execute(f"drop function if exists {f}")
