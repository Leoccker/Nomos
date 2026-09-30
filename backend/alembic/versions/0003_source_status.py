"""Mark what the consolidated source says about each article.

Revision ID: 0003_source_status
Revises: 0002_public_corpus
"""

from alembic import op

revision = "0003_source_status"
down_revision = "0002_public_corpus"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE provision_version ADD COLUMN source_status text NOT NULL DEFAULT 'texto_consolidado'")
    op.execute("ALTER TABLE provision_version ADD CONSTRAINT source_status_valid CHECK (source_status IN ('texto_consolidado', 'revogado'))")


def downgrade() -> None:
    op.execute("ALTER TABLE provision_version DROP COLUMN source_status")
