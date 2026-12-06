"""The newsletter list (app/newsletter.py): everyone who signed up from the pop-up, when making an account, or on
their account page, with how often they want to hear and whether they have unsubscribed. The audit trail covers it
by itself (0008); its unsubscribe_token shows there as "(hidden)".

Revision ID: 0010
Revises: 0009
Created: 2026-12-06 20:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('newsletter_subscribers',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('frequency', sa.String(length=10), server_default='monthly', nullable=False),
    sa.Column('source', sa.String(length=10), nullable=False),
    sa.Column('page', sa.String(length=300), nullable=True),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('unsubscribe_token', sa.String(length=64), server_default=sa.text("replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '')"), nullable=False),
    sa.Column('ip', postgresql.INET(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('subscribed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('unsubscribed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("frequency in ('weekly', 'monthly', 'occasional')", name=op.f('ck_newsletter_subscribers_frequency')),
    sa.CheckConstraint("source in ('popup', 'sign-up', 'account', 'admin')", name=op.f('ck_newsletter_subscribers_source')),
    sa.CheckConstraint('email = lower(email)', name=op.f('ck_newsletter_subscribers_email_lower')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_newsletter_subscribers_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_newsletter_subscribers')),
    sa.UniqueConstraint('email', name=op.f('uq_newsletter_subscribers_email')),
    sa.UniqueConstraint('unsubscribe_token', name=op.f('uq_newsletter_subscribers_unsubscribe_token'))
    )
    op.create_index(op.f('ix_newsletter_subscribers_user_id'), 'newsletter_subscribers', ['user_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_newsletter_subscribers_user_id'), table_name='newsletter_subscribers')
    op.drop_table('newsletter_subscribers')
