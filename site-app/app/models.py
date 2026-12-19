"""The database tables (docs/site-comments-plan.md, "Data").

A change here needs a migration: from site-app/, run
    .venv/bin/alembic revision --autogenerate -m "what changed"
then read the new file in migrations/versions/ before using it. tests/test_migrations.py fails if the two disagree.
"""
from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Computed, Date, DateTime, Float, ForeignKey, Identity, Index, Integer,
    MetaData, String, Text, func, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Predictable constraint names, so later migrations can find them
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# 64 random hex characters, made by the database (gen_random_uuid is built into PostgreSQL 13 and later)
RANDOM_TOKEN_SQL = "replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '')"

# What visitors can see. held: matched the publishing exclusion list, waiting for Richard. hidden: hidden by Richard.
STATUSES = "status in ('live', 'held', 'hidden')"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def created():
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def ident():
    return mapped_column(BigInteger, Identity(), primary_key=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = ident()
    email: Mapped[str] = mapped_column(String(254), unique=True)  # stored in lower case; never shown on the site
    display_name: Mapped[str | None] = mapped_column(String(40))  # chosen at first sign-in
    is_admin: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    reply_emails: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    # in the "turn off reply emails" link, which works without signing in
    unsubscribe_token: Mapped[str] = mapped_column(String(64), unique=True, server_default=text(RANDOM_TOKEN_SQL))
    banned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ban_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lower"),
        # no two people can share a display name, whatever the capitals
        Index("uq_users_display_name_lower", func.lower(text("display_name")), unique=True),
    )


class ProviderAccount(Base):
    """A Google, Microsoft, LinkedIn or Facebook account that signs in as a user."""
    __tablename__ = "identities"
    id: Mapped[int] = ident()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    subject: Mapped[str] = mapped_column(String(255))  # the provider's own id for the account
    email: Mapped[str | None] = mapped_column(String(254))
    created_at: Mapped[datetime] = created()
    __table_args__ = (
        CheckConstraint("provider in ('google', 'microsoft', 'linkedin', 'facebook')", name="provider"),
        Index("uq_identities_provider_subject", "provider", "subject", unique=True),
    )


class LoginLink(Base):
    """A one-time email sign-in link. Only a hash of the link's token is kept."""
    __tablename__ = "login_links"
    id: Mapped[int] = ident()
    email: Mapped[str] = mapped_column(String(254), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    ip: Mapped[str | None] = mapped_column(INET)  # for limits on how many links one connection asks for
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_path: Mapped[str | None] = mapped_column(String(300))  # the site page to go back to once signed in
    # Set when the link confirms an address a sign-in provider didn't vouch for (Facebook, say): using the link in
    # the browser that started that sign-in (its hd_link cookie) also joins the provider account to the user.
    provider: Mapped[str | None] = mapped_column(String(20))
    subject: Mapped[str | None] = mapped_column(String(255))
    browser_hash: Mapped[str | None] = mapped_column(String(64))


class SignInStart(Base):
    """A sign-in with Google (and later Microsoft, LinkedIn or Facebook) that has been started but not finished.
    It lasts 10 minutes and works once, and only in the browser that started it. Only a hash of its state is kept."""
    __tablename__ = "sign_in_starts"
    id: Mapped[int] = ident()
    provider: Mapped[str] = mapped_column(String(20))
    state_hash: Mapped[str] = mapped_column(String(64), unique=True)  # the state sent to the provider and back
    browser_hash: Mapped[str] = mapped_column(String(64))  # the hd_oauth cookie set in the browser that started it
    nonce: Mapped[str] = mapped_column(String(64))  # must come back inside the provider's ID token
    verifier: Mapped[str] = mapped_column(String(128))  # PKCE: proves the code is swapped by whoever started it
    next_path: Mapped[str | None] = mapped_column(String(300))
    ip: Mapped[str | None] = mapped_column(INET, index=True)  # for a limit on how many sign-ins one connection starts
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("provider in ('google', 'microsoft', 'linkedin', 'facebook')", name="provider"),
    )


class UserSession(Base):
    """Someone signed in. Only a hash of the cookie's token is kept."""
    __tablename__ = "sessions"
    id: Mapped[int] = ident()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))  # admin sessions last 12 hours
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Board(Base):
    __tablename__ = "boards"
    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)


class Topic(Base):
    __tablename__ = "topics"
    id: Mapped[int] = ident()
    board_id: Mapped[int] = mapped_column(ForeignKey("boards.id"), index=True)
    # kept when its author deletes their account, so other people's replies stay
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(140))
    status: Mapped[str] = mapped_column(String(10), server_default="live")
    pinned: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    locked: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = created()
    last_post_at: Mapped[datetime] = created()
    search: Mapped[str] = mapped_column(TSVECTOR, Computed("to_tsvector('english', title)", persisted=True))
    __table_args__ = (
        CheckConstraint(STATUSES, name="status"),
        Index("uq_topics_board_slug", "board_id", "slug", unique=True),
        Index("ix_topics_search", "search", postgresql_using="gin"),
    )


class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = ident()
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text)
    quoted_post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(10), server_default="live")
    created_at: Mapped[datetime] = created()
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # deleted by its author
    search: Mapped[str] = mapped_column(TSVECTOR, Computed("to_tsvector('english', body)", persisted=True))
    __table_args__ = (
        CheckConstraint(STATUSES, name="status"),
        CheckConstraint("char_length(body) between 1 and 10000", name="body_length"),
        Index("ix_posts_search", "search", postgresql_using="gin"),
    )


class Like(Base):
    __tablename__ = "likes"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True, index=True)
    created_at: Mapped[datetime] = created()


class Report(Base):
    """A visitor's "Report this" on a post."""
    __tablename__ = "reports"
    id: Mapped[int] = ident()
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    reporter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    ip: Mapped[str | None] = mapped_column(INET)  # for limits on reports from people who aren't signed in
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    outcome: Mapped[str | None] = mapped_column(Text)


class ReplyEmailLog(Base):
    """When someone was last emailed about replies in a topic, so a busy topic sends one email per half hour."""
    __tablename__ = "reply_email_log"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True, index=True)
    sent_at: Mapped[datetime] = created()


class AdminLog(Base):
    """Every action taken in the site admin, in any section."""
    __tablename__ = "admin_log"
    id: Mapped[int] = ident()
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(60))  # for example post.hide, user.ban
    target_type: Mapped[str | None] = mapped_column(String(30))
    target_id: Mapped[int | None] = mapped_column(BigInteger)
    reason: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created()


class SiteError(Base):
    """An error on the site (6 Dec 2026): a script failing in someone's browser, or the site app failing to answer.
    The same error happening again adds to its count instead of making a new row. Nothing here says who it happened
    to: no address, account or query string is kept (see app/errors.py)."""
    __tablename__ = "site_errors"
    id: Mapped[int] = ident()
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)  # a hash of where and what, for grouping
    kind: Mapped[str] = mapped_column(String(10))
    message: Mapped[str] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(300))  # file and line, or the site app's address
    stack: Mapped[str | None] = mapped_column(Text)  # the latest one
    page: Mapped[str | None] = mapped_column(String(300))  # the page it last happened on, without its query
    browser: Mapped[str | None] = mapped_column(String(300))  # the latest browser's user agent
    count: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    first_seen: Mapped[datetime] = created()
    last_seen: Mapped[datetime] = created()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint("kind in ('browser', 'server')", name="kind"),)


class AuditEntry(Base):
    """One insert, change or deletion in any table (6 Dec 2026), written by the database itself: a trigger on every
    table, and on each new table as soon as it is made (migrations/versions/0008_audit_trail.py says how). Only
    added to, never changed, except that deleting an account wipes old_data and new_data from its rows."""
    __tablename__ = "audit_log"
    id: Mapped[int] = ident()
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    table_name: Mapped[str] = mapped_column(String(63))
    action: Mapped[str] = mapped_column(String(8))  # INSERT, UPDATE, DELETE or TRUNCATE
    row_id: Mapped[str | None] = mapped_column(String(300))  # the primary key, as text
    user_id: Mapped[int | None] = mapped_column(BigInteger, index=True)  # whose row it is (no foreign key: kept after)
    actor_id: Mapped[int | None] = mapped_column(BigInteger, index=True)  # who was signed in when it was made
    source: Mapped[str | None] = mapped_column(String(300))  # "PATCH /api/me", "migration", or the database user
    changed: Mapped[list[str] | None] = mapped_column(ARRAY(Text))  # for a change: the columns that changed
    old_data: Mapped[dict | None] = mapped_column(JSONB)
    new_data: Mapped[dict | None] = mapped_column(JSONB)
    forgotten_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # its account was deleted
    __table_args__ = (
        CheckConstraint("action in ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')", name="action"),
        Index("ix_audit_log_table_row", "table_name", "row_id"),
    )


class Visit(Base):
    """One page view on the site (6 Dec 2026), sent by visits.js on every page, including pages the site switches to
    without loading a new one. Where the visitor came from is worked out when it is recorded (app/visits.py). Kept
    for 14 months, like Google Analytics. Left out of the audit trail (0009), which would otherwise copy every row."""
    __tablename__ = "visits"
    id: Mapped[int] = ident()
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    # one per browser tab, so a visit's later pages keep the source it arrived from (sessionStorage, not a cookie)
    session_id: Mapped[str | None] = mapped_column(String(36), index=True)
    landing: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))  # the first page in its tab
    path: Mapped[str] = mapped_column(String(500))
    query: Mapped[str | None] = mapped_column(String(1000))
    title: Mapped[str | None] = mapped_column(String(300))
    referrer: Mapped[str | None] = mapped_column(String(1000))
    referrer_host: Mapped[str | None] = mapped_column(String(255))
    # where the visit came from: "google", "linkedin", "(direct)", a referring site's address, or a utm_source
    source: Mapped[str] = mapped_column(String(255))
    medium: Mapped[str] = mapped_column(String(50))  # organic, social, referral, email, ai, cpc, campaign, direct...
    utm_source: Mapped[str | None] = mapped_column(String(255))
    utm_medium: Mapped[str | None] = mapped_column(String(255))
    utm_campaign: Mapped[str | None] = mapped_column(String(255))
    utm_term: Mapped[str | None] = mapped_column(String(255))
    utm_content: Mapped[str | None] = mapped_column(String(255))
    click_id: Mapped[str | None] = mapped_column(String(20))  # which ad click id was on the address: gclid, fbclid...
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(500))
    browser: Mapped[str | None] = mapped_column(String(40))
    os: Mapped[str | None] = mapped_column(String(40))
    device: Mapped[str | None] = mapped_column(String(10))  # desktop, mobile, tablet or bot
    is_bot: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    country: Mapped[str | None] = mapped_column(String(2))  # only if a proxy in front says it (none does yet)
    language: Mapped[str | None] = mapped_column(String(100))  # the browser's languages, most wanted first
    timezone: Mapped[str | None] = mapped_column(String(60))
    screen: Mapped[str | None] = mapped_column(String(20))  # width x height
    viewport: Mapped[str | None] = mapped_column(String(20))
    pixel_ratio: Mapped[float | None] = mapped_column(Float)
    connection: Mapped[str | None] = mapped_column(String(10))  # 4g, 3g... (Chrome only)
    navigation: Mapped[str | None] = mapped_column(String(20))  # navigate, reload, back_forward or in-page
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    __table_args__ = (Index("ix_visits_source_at", "source", "at"),)


# how often a newsletter subscriber wants to hear: weekly, monthly, or only now and then
FREQUENCIES = ("weekly", "monthly", "occasional")


class Subscriber(Base):
    """Someone on the newsletter list (6 Dec 2026), from the pop-up on the site, signing up for an account, or their
    account page (app/newsletter.py). Unsubscribing keeps the row, marked, so the admin can see who left and the
    address isn't emailed again by mistake; deleting the account deletes the row."""
    __tablename__ = "newsletter_subscribers"
    id: Mapped[int] = ident()
    email: Mapped[str] = mapped_column(String(254), unique=True)  # in lower case
    frequency: Mapped[str] = mapped_column(String(10), server_default="monthly")
    source: Mapped[str] = mapped_column(String(10))  # popup, sign-up, account or admin
    page: Mapped[str | None] = mapped_column(String(300))  # the page they subscribed on, without its query
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # in every newsletter's "unsubscribe" and "change how often" links, which work without signing in
    unsubscribe_token: Mapped[str] = mapped_column(String(64), unique=True, server_default=text(RANDOM_TOKEN_SQL))
    ip: Mapped[str | None] = mapped_column(INET)  # for a limit on sign-ups from one connection
    created_at: Mapped[datetime] = created()  # first subscribed
    subscribed_at: Mapped[datetime] = created()  # latest subscribed (again)
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lower"),
        CheckConstraint("frequency in ('weekly', 'monthly', 'occasional')", name="frequency"),
        CheckConstraint("source in ('popup', 'sign-up', 'account', 'admin')", name="source"),
    )


class Redirect(Base):
    """An address the admin sends somewhere else (19 Dec 2026, app/redirects.py). Two kinds, told apart by the address:
    a short link for posts, /go/<name>, which lands on its page with the post's UTM tags added, and an old address
    (any other) sent on to a page of the site or another site. Only used when nothing on the site answers that
    address: Caddy asks the site app before it shows the 404 page. Uses are counted in redirect_uses."""
    __tablename__ = "redirects"
    id: Mapped[int] = ident()
    # the address it answers, without a query: starts with "/", no "/" or ".html" on the end; /go/ names in lower case
    from_path: Mapped[str] = mapped_column(String(300), unique=True)
    # a page of the site ("/press", query and #part allowed) or a whole address on another site ("https://...")
    to_url: Mapped[str] = mapped_column(String(1000))
    permanent: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))  # 301, or 302 when false
    utm_source: Mapped[str | None] = mapped_column(String(50))
    utm_medium: Mapped[str | None] = mapped_column(String(50))
    utm_campaign: Mapped[str | None] = mapped_column(String(100))
    utm_content: Mapped[str | None] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(String(300))  # what it's for, e.g. "X post, 21 Dec"
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = created()
    __table_args__ = (CheckConstraint("left(from_path, 1) = '/'", name="from_path_starts_with_slash"),)


class RedirectUse(Base):
    """How many times a redirect was used each day (19 Dec 2026): people, and link checkers and preview fetchers
    (bots) counted apart. Left out of the audit trail, like visits: every use would otherwise copy itself there."""
    __tablename__ = "redirect_uses"
    redirect_id: Mapped[int] = mapped_column(ForeignKey("redirects.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    uses: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    bot_uses: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    last_used_at: Mapped[datetime] = created()
