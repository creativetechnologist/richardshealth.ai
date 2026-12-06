"""Site errors: errors in visitors' browsers and in the site app, grouped, for the admin's Errors section.

Revision ID: 0007
Revises: 0006
Created: 2026-12-06 20:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('site_errors',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('message', sa.Text(), nullable=False),
    sa.Column('location', sa.String(length=300), nullable=True),
    sa.Column('stack', sa.Text(), nullable=True),
    sa.Column('page', sa.String(length=300), nullable=True),
    sa.Column('browser', sa.String(length=300), nullable=True),
    sa.Column('count', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('first_seen', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("kind in ('browser', 'server')", name=op.f('ck_site_errors_kind')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_site_errors')),
    sa.UniqueConstraint('fingerprint', name=op.f('uq_site_errors_fingerprint'))
    )


def downgrade():
    op.drop_table('site_errors')
