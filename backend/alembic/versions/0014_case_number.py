"""Short sequential case number shown to users next to the title.

Revision ID: 0014_case_number
Revises: 0013_case_profile
"""

from alembic import op

revision = "0014_case_number"
down_revision = "0013_case_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Identity columns skip sequence privilege checks, so nomos_app needs no new grant.
    op.execute("ALTER TABLE legal_case ADD COLUMN number bigint GENERATED ALWAYS AS IDENTITY UNIQUE")


def downgrade() -> None:
    op.execute("ALTER TABLE legal_case DROP COLUMN number")
