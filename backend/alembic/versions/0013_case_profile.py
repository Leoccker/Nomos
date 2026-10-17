"""Encrypted case profile (client, area, process number, notes).

Revision ID: 0013_case_profile
Revises: 0012_hosted_embeddings
"""

from alembic import op

revision = "0013_case_profile"
down_revision = "0012_hosted_embeddings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE legal_case ADD COLUMN profile_ciphertext bytea")


def downgrade() -> None:
    op.execute("ALTER TABLE legal_case DROP COLUMN profile_ciphertext")
