"""Forward-compatible permissions, audit and cancellation for private workflows.

Revision ID: 0006_stage23_hardening
Revises: 0005_documents
"""

from alembic import op

revision = "0006_stage23_hardening"
down_revision = "0005_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        GRANT EXECUTE ON FUNCTION worker_has_case(uuid) TO nomos_app;
        GRANT UPDATE ON document_page TO nomos_worker;
        DROP POLICY IF EXISTS document_page_update ON document_page;
        CREATE POLICY document_page_update ON document_page FOR UPDATE TO nomos_worker
          USING (case_id=nomos_cid() AND worker_has_case(case_id))
          WITH CHECK (case_id=nomos_cid() AND worker_has_case(case_id));
        CREATE OR REPLACE FUNCTION log_case_denial(target uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        BEGIN
          IF nomos_uid() IS NOT NULL AND EXISTS(SELECT 1 FROM legal_case WHERE id=target AND status='active') THEN
            INSERT INTO audit_event(id,case_id,actor_id,operation,outcome)
              VALUES(gen_random_uuid(),target,nomos_uid(),'case.access','denied');
          END IF;
        END $$;
        REVOKE ALL ON FUNCTION log_case_denial(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION log_case_denial(uuid) TO nomos_app;
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION begin_case_delete(target uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        DECLARE owner uuid;
        BEGIN
          SELECT owner_id INTO owner FROM legal_case WHERE id=target FOR UPDATE;
          IF owner IS NULL THEN
            RETURN EXISTS(SELECT 1 FROM deletion_ledger WHERE case_id=target AND actor_id=nomos_uid());
          END IF;
          IF owner<>nomos_uid() THEN RAISE EXCEPTION 'case not found' USING ERRCODE='42501'; END IF;
          UPDATE ingestion_job SET status='cancelled',lease_token=NULL,lease_until=NULL,
            updated_at=now() WHERE case_id=target AND status IN ('queued','processing','failed');
          UPDATE document_version SET processing_status='cancelled'
            WHERE case_id=target AND processing_status IN ('queued','processing','failed');
          UPDATE legal_case SET status='deleting',updated_at=now() WHERE id=target;
          RETURN true;
        END $$;
    """)


def downgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION begin_case_delete(target uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        DECLARE owner uuid;
        BEGIN
          SELECT owner_id INTO owner FROM legal_case WHERE id=target FOR UPDATE;
          IF owner IS NULL THEN
            RETURN EXISTS(SELECT 1 FROM deletion_ledger WHERE case_id=target AND actor_id=nomos_uid());
          END IF;
          IF owner<>nomos_uid() THEN RAISE EXCEPTION 'case not found' USING ERRCODE='42501'; END IF;
          UPDATE legal_case SET status='deleting',updated_at=now() WHERE id=target;
          RETURN true;
        END $$;
        DROP FUNCTION log_case_denial(uuid);
        DROP POLICY document_page_update ON document_page;
        REVOKE UPDATE ON document_page FROM nomos_worker;
        REVOKE EXECUTE ON FUNCTION worker_has_case(uuid) FROM nomos_app;
    """)
