"""Encrypted per-law note written by case editors.

Revision ID: 0011_case_law_note
Revises: 0010_case_law_delete
"""

from alembic import op

revision = "0011_case_law_note"
down_revision = "0010_case_law_delete"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE case_law ADD COLUMN note_ciphertext bytea;
        CREATE POLICY case_law_update ON case_law FOR UPDATE TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'editor'))
          WITH CHECK (case_id=nomos_cid() AND can_access_case(case_id,'editor'));
        GRANT UPDATE (note_ciphertext) ON case_law TO nomos_app;
    """)


def downgrade() -> None:
    op.execute("""
        REVOKE UPDATE (note_ciphertext) ON case_law FROM nomos_app;
        DROP POLICY case_law_update ON case_law;
        ALTER TABLE case_law DROP COLUMN note_ciphertext;
    """)
