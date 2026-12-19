"""Redirects and short links (app/redirects.py, 19 Dec 2026): addresses the admin sends somewhere else, old addresses
and /go/<name> short links for posts, and a count of their uses each day.

redirects is covered by the audit trail by itself (0008), so every change made in the admin is recorded.
redirect_uses is left out, like visits (0009): every use would otherwise copy itself into audit_log. audit_attach()
is redefined here with the longer list, before the table is made, so the event trigger skips it too.

Revision ID: 0011
Revises: 0010
Created: 2026-12-19 09:00:00
"""
import runpy
from pathlib import Path

from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

# tables the audit trail leaves alone, besides audit_log itself
UNAUDITED = ("visits", "redirect_uses")


def attach_skipping(tables):
    """0009's audit_attach(), skipping the tables given (its SQL is read from 0009, so the two can't drift apart)."""
    v0009 = runpy.run_path(str(Path(__file__).with_name("0009_visits.py")))
    op.execute(v0009["ATTACH"] % ("array[" + ", ".join(f"'{t}'" for t in tables) + "]::name[]"))


def upgrade():
    attach_skipping(UNAUDITED)
    op.create_table('redirects',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('from_path', sa.String(length=300), nullable=False),
    sa.Column('to_url', sa.String(length=1000), nullable=False),
    sa.Column('permanent', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('utm_source', sa.String(length=50), nullable=True),
    sa.Column('utm_medium', sa.String(length=50), nullable=True),
    sa.Column('utm_campaign', sa.String(length=100), nullable=True),
    sa.Column('utm_content', sa.String(length=100), nullable=True),
    sa.Column('note', sa.String(length=300), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("left(from_path, 1) = '/'", name=op.f('ck_redirects_from_path_starts_with_slash')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_redirects')),
    sa.UniqueConstraint('from_path', name=op.f('uq_redirects_from_path'))
    )
    op.create_table('redirect_uses',
    sa.Column('redirect_id', sa.BigInteger(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('uses', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('bot_uses', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['redirect_id'], ['redirects.id'], name=op.f('fk_redirect_uses_redirect_id_redirects'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('redirect_id', 'day', name=op.f('pk_redirect_uses'))
    )


def downgrade():
    op.drop_table('redirect_uses')
    op.drop_table('redirects')
    attach_skipping(("visits",))
