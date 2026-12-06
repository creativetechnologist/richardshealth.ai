"""Visits: one row for each page view on the site, for the admin's Visitors section (app/visits.py).

The visits table is left out of the audit trail (0008): every page view would otherwise copy itself into audit_log,
doubling what is written and burying the changes people make. audit_attach() now skips the tables named in
UNAUDITED, so neither the event trigger nor audit_attach_all() puts the triggers back.

Revision ID: 0009
Revises: 0008
Created: 2026-12-06 22:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None

# tables the audit trail leaves alone, besides audit_log itself
UNAUDITED = ("visits",)

ATTACH = """
create or replace function audit_attach(tbl regclass) returns boolean language plpgsql as $$
begin
  if exists (select 1 from pg_trigger where tgrelid = tbl and tgname = 'audit')
     or (select relname from pg_class where oid = tbl) = any(%s) then
    return false;
  end if;
  execute format('create trigger audit after insert or update or delete on %%s for each row execute function audit_row()', tbl);
  execute format('create trigger audit_truncate after truncate on %%s for each statement execute function audit_row()', tbl);
  return true;
end
$$
"""


def upgrade():
    op.execute(ATTACH % ("array[" + ", ".join(f"'{t}'" for t in UNAUDITED) + "]::name[]"))
    op.create_table('visits',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('session_id', sa.String(length=36), nullable=True),
    sa.Column('landing', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('path', sa.String(length=500), nullable=False),
    sa.Column('query', sa.String(length=1000), nullable=True),
    sa.Column('title', sa.String(length=300), nullable=True),
    sa.Column('referrer', sa.String(length=1000), nullable=True),
    sa.Column('referrer_host', sa.String(length=255), nullable=True),
    sa.Column('source', sa.String(length=255), nullable=False),
    sa.Column('medium', sa.String(length=50), nullable=False),
    sa.Column('utm_source', sa.String(length=255), nullable=True),
    sa.Column('utm_medium', sa.String(length=255), nullable=True),
    sa.Column('utm_campaign', sa.String(length=255), nullable=True),
    sa.Column('utm_term', sa.String(length=255), nullable=True),
    sa.Column('utm_content', sa.String(length=255), nullable=True),
    sa.Column('click_id', sa.String(length=20), nullable=True),
    sa.Column('ip', postgresql.INET(), nullable=True),
    sa.Column('user_agent', sa.String(length=500), nullable=True),
    sa.Column('browser', sa.String(length=40), nullable=True),
    sa.Column('os', sa.String(length=40), nullable=True),
    sa.Column('device', sa.String(length=10), nullable=True),
    sa.Column('is_bot', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('country', sa.String(length=2), nullable=True),
    sa.Column('language', sa.String(length=100), nullable=True),
    sa.Column('timezone', sa.String(length=60), nullable=True),
    sa.Column('screen', sa.String(length=20), nullable=True),
    sa.Column('viewport', sa.String(length=20), nullable=True),
    sa.Column('pixel_ratio', sa.Float(), nullable=True),
    sa.Column('connection', sa.String(length=10), nullable=True),
    sa.Column('navigation', sa.String(length=20), nullable=True),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_visits_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_visits'))
    )
    op.create_index(op.f('ix_visits_at'), 'visits', ['at'], unique=False)
    op.create_index(op.f('ix_visits_session_id'), 'visits', ['session_id'], unique=False)
    op.create_index('ix_visits_source_at', 'visits', ['source', 'at'], unique=False)
    op.create_index(op.f('ix_visits_user_id'), 'visits', ['user_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_visits_user_id'), table_name='visits')
    op.drop_index('ix_visits_source_at', table_name='visits')
    op.drop_index(op.f('ix_visits_session_id'), table_name='visits')
    op.drop_index(op.f('ix_visits_at'), table_name='visits')
    op.drop_table('visits')
    op.execute(ATTACH % "array[]::name[]")
