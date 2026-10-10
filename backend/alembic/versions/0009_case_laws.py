"""Per-case saved constitutional provisions.

Revision ID: 0009_case_laws
Revises: 0008_e5_dimensions
"""

from alembic import op

revision = "0009_case_laws"
down_revision = "0008_e5_dimensions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE case_law (
          case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
          provision_id bigint NOT NULL REFERENCES provision(id),
          source_version_id bigint NOT NULL REFERENCES provision_version(id),
          content_sha256 char(64) NOT NULL,
          added_by uuid NOT NULL REFERENCES app_user(id),
          created_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY(case_id,provision_id)
        );
        ALTER TABLE case_law ENABLE ROW LEVEL SECURITY;
        ALTER TABLE case_law FORCE ROW LEVEL SECURITY;
        CREATE POLICY case_law_read ON case_law FOR SELECT TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'viewer'));
        CREATE POLICY case_law_insert ON case_law FOR INSERT TO nomos_app
          WITH CHECK (case_id=nomos_cid() AND added_by=nomos_uid() AND can_access_case(case_id,'editor'));
        GRANT SELECT,INSERT ON case_law TO nomos_app;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE case_law")
