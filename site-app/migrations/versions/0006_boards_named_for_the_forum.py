"""Board wording for the forum: the site is now called a forum everywhere, not comments (6 Dec 2026).

"Site comments" becomes "Site feedback", and the My health board's description loses "comments". The new
wording is shown on the site, so it was checked against the publishing exclusion list (publish_guard.py).

Revision ID: 0006
Revises: 0005
Created: 2026-12-06 18:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

# slug: (old name, old description), (new name, new description)
CHANGES = {
    "site": (("Site comments", "What you think of the site: what works, what doesn't, and what you'd like to see."),
             ("Site feedback", "What you think of the site: what works, what doesn't, and what you'd like to see.")),
    "my-health": (("My health", "Questions and comments about my health, my weight loss and the data on this site."),
                  ("My health", "Questions and thoughts about my health, my weight loss and the data on this site.")),
}

UPDATE = sa.text("update boards set name = :name, description = :description where slug = :slug")


def upgrade():
    for slug, (_, (name, description)) in CHANGES.items():
        op.get_bind().execute(UPDATE, {"slug": slug, "name": name, "description": description})


def downgrade():
    for slug, ((name, description), _) in CHANGES.items():
        op.get_bind().execute(UPDATE, {"slug": slug, "name": name, "description": description})
