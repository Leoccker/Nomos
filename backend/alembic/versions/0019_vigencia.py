"""Periods of each article's wording.

Revision ID: 0019_vigencia
Revises: 0018_document_account_delete
"""

from alembic import op

revision = "0019_vigencia"
down_revision = "0018_document_account_delete"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE EXTENSION IF NOT EXISTS btree_gist;
        -- valid_from NULL: a law without verified history. valid_to NULL: the wording the page shows today.
        ALTER TABLE provision_version
          ADD COLUMN valid_from date,
          ADD COLUMN valid_to date,
          ADD COLUMN legal_status text CHECK (legal_status IN ('vigente','revogado','sem_vigencia')),
          ADD COLUMN fonte_alteracao text,
          ADD CONSTRAINT period_valid CHECK (valid_from < valid_to),
          ADD CONSTRAINT period_known CHECK ((valid_from IS NULL) = (legal_status IS NULL)
                                             AND (valid_to IS NULL OR valid_from IS NOT NULL)),
          DROP CONSTRAINT source_status_valid,
          ADD CONSTRAINT source_status_valid CHECK (source_status IN ('texto_consolidado','revogado','historico')),
          DROP CONSTRAINT provision_version_provision_id_snapshot_id_key,
          -- Without history the range is unbounded, so a second row for the article is refused too.
          ADD CONSTRAINT provision_version_no_overlap EXCLUDE USING gist
            (provision_id WITH =, snapshot_id WITH =, daterange(valid_from,valid_to) WITH &&);
        CREATE UNIQUE INDEX provision_version_current ON provision_version(provision_id,snapshot_id)
          WHERE valid_to IS NULL;
    """)


def downgrade() -> None:
    # Saved laws and the index may point at old wordings: remove those first, or this refuses.
    op.execute("""
        DELETE FROM provision_version WHERE valid_to IS NOT NULL;
        DROP INDEX provision_version_current;
        ALTER TABLE provision_version
          DROP CONSTRAINT provision_version_no_overlap,
          ADD CONSTRAINT provision_version_provision_id_snapshot_id_key UNIQUE (provision_id,snapshot_id),
          DROP CONSTRAINT source_status_valid,
          ADD CONSTRAINT source_status_valid CHECK (source_status IN ('texto_consolidado','revogado')),
          DROP COLUMN valid_from, DROP COLUMN valid_to, DROP COLUMN legal_status, DROP COLUMN fonte_alteracao;
        DROP EXTENSION btree_gist;
    """)
