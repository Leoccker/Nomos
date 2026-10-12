"""Let editors remove saved constitutional provisions from a case.

Revision ID: 0010_case_law_delete
Revises: 0009_case_laws
"""

from alembic import op

revision = "0010_case_law_delete"
down_revision = "0009_case_laws"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE POLICY case_law_delete ON case_law FOR DELETE TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'editor'));
        GRANT DELETE ON case_law TO nomos_app;
    """)


def downgrade() -> None:
    op.execute("""
        REVOKE DELETE ON case_law FROM nomos_app;
        DROP POLICY case_law_delete ON case_law;
    """)
