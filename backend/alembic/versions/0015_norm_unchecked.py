"""Since when a law could not be checked against Planalto, so readers see that its text may be out of date.

Revision ID: 0015_norm_unchecked
Revises: 0014_case_number
"""

from alembic import op

revision = "0015_norm_unchecked"
down_revision = "0014_case_number"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE norm ADD COLUMN unchecked_since date")


def downgrade() -> None:
    op.execute("ALTER TABLE norm DROP COLUMN unchecked_since")
