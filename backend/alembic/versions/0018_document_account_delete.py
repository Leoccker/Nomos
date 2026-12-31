"""Deletion of one document and of an account.

Revision ID: 0018_document_account_delete
Revises: 0017_plans
"""

from alembic import op

revision = "0018_document_account_delete"
down_revision = "0017_plans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE POLICY document_delete ON document FOR DELETE TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'editor'));
        GRANT DELETE ON document TO nomos_app;
        -- Includes cases whose earlier deletion failed, which the read policy hides.
        CREATE FUNCTION owned_case_ids() RETURNS SETOF uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
          SELECT id FROM legal_case WHERE owner_id=nomos_uid()
        $$;
        -- The row stays without personal data, because audits and other people's cases point to its id.
        -- Returns false, changing nothing, while the user still owns a case.
        CREATE FUNCTION close_account() RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        BEGIN
          -- The lock makes a case being created finish first, so the check below sees it.
          PERFORM 1 FROM app_user WHERE id=nomos_uid() FOR UPDATE;
          IF EXISTS(SELECT 1 FROM legal_case WHERE owner_id=nomos_uid()) THEN RETURN false; END IF;
          DELETE FROM auth_session WHERE user_id=nomos_uid();
          DELETE FROM password_reset_token WHERE user_id=nomos_uid();
          DELETE FROM chat_usage WHERE user_id=nomos_uid();
          DELETE FROM case_member WHERE user_id=nomos_uid();
          UPDATE app_user SET email='deleted:'||id,password_hash='',active=false WHERE id=nomos_uid();
          RETURN true;
        END $$;
        REVOKE ALL ON FUNCTION owned_case_ids(),close_account() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION owned_case_ids(),close_account() TO nomos_app;
    """)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION close_account(),owned_case_ids();
        REVOKE DELETE ON document FROM nomos_app;
        DROP POLICY document_delete ON document;
    """)
