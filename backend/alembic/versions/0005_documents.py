"""Encrypted document versions, extraction jobs, page quality and private FTS.

Revision ID: 0005_documents
Revises: 0004_identity_cases
"""

from alembic import op

revision = "0005_documents"
down_revision = "0004_identity_cases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE document (
            id uuid PRIMARY KEY,
            case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
            name text NOT NULL CHECK (length(name) BETWEEN 1 AND 180),
            created_by uuid NOT NULL REFERENCES app_user(id),
            current_version_id uuid,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX document_case ON document(case_id,created_at DESC);
        CREATE TABLE document_version (
            id uuid PRIMARY KEY,
            case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
            document_id uuid NOT NULL REFERENCES document(id) ON DELETE CASCADE,
            version_no integer NOT NULL CHECK (version_no>0),
            original_name text NOT NULL,
            media_type text NOT NULL CHECK (media_type IN ('application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document','text/plain')),
            blob_key text NOT NULL UNIQUE,
            source_sha256 char(64) NOT NULL,
            byte_size integer NOT NULL CHECK (byte_size BETWEEN 1 AND 20971520),
            processing_status text NOT NULL DEFAULT 'queued' CHECK (processing_status IN ('queued','processing','ready','partial','failed','cancelled')),
            extraction_method text NOT NULL DEFAULT 'none' CHECK (extraction_method IN ('none','text_layer','ocr','mixed')),
            extracted_ciphertext bytea,
            char_count integer NOT NULL DEFAULT 0,
            failure_code text,
            created_at timestamptz NOT NULL DEFAULT now(),
            processed_at timestamptz,
            UNIQUE(document_id,version_no),
            UNIQUE(id,case_id)
        );
        ALTER TABLE document ADD CONSTRAINT document_current_version_fk
          FOREIGN KEY (current_version_id) REFERENCES document_version(id) DEFERRABLE INITIALLY DEFERRED;
        CREATE INDEX document_version_case ON document_version(case_id,document_id,version_no DESC);
        CREATE TABLE document_page (
            version_id uuid NOT NULL REFERENCES document_version(id) ON DELETE CASCADE,
            case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
            page_no integer NOT NULL CHECK (page_no>0),
            method text NOT NULL CHECK (method IN ('text_layer','ocr','none')),
            quality_score numeric(5,2) NOT NULL CHECK (quality_score BETWEEN 0 AND 100),
            char_count integer NOT NULL CHECK (char_count>=0),
            warning text,
            PRIMARY KEY(version_id,page_no)
        );
        CREATE TABLE ingestion_job (
            id uuid PRIMARY KEY,
            case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
            version_id uuid NOT NULL UNIQUE REFERENCES document_version(id) ON DELETE CASCADE,
            idempotency_key text NOT NULL UNIQUE,
            status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','processing','done','failed','cancelled')),
            attempts integer NOT NULL DEFAULT 0 CHECK (attempts>=0),
            lease_token uuid,
            lease_until timestamptz,
            failure_code text,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ingestion_job_queue ON ingestion_job(status,lease_until,created_at);
        CREATE TABLE private_chunk (
            id uuid PRIMARY KEY,
            case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
            version_id uuid NOT NULL REFERENCES document_version(id) ON DELETE CASCADE,
            page_no integer NOT NULL,
            text text NOT NULL,
            content_sha256 char(64) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE(version_id,page_no)
        );
        CREATE INDEX private_chunk_fts ON private_chunk USING gin(to_tsvector('portuguese',text));
        CREATE INDEX private_chunk_case ON private_chunk(case_id,version_id);
    """)
    op.execute("""
        CREATE FUNCTION worker_has_case(target uuid) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
          SELECT session_user='nomos_worker' AND target=nomos_cid() AND EXISTS(
            SELECT 1 FROM ingestion_job j JOIN legal_case c ON c.id=j.case_id
            WHERE j.id=nullif(current_setting('nomos.job_id',true),'')::uuid
              AND j.lease_token=nullif(current_setting('nomos.lease_token',true),'')::uuid
              AND j.case_id=target AND j.status='processing' AND j.lease_until>now()
              AND c.status='active'
          )
        $$;
        REVOKE ALL ON FUNCTION worker_has_case(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION nomos_cid(),worker_has_case(uuid) TO nomos_worker;
    """)
    for table in ("document", "document_version", "document_page", "ingestion_job", "private_chunk"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_read ON {table} FOR SELECT TO nomos_app,nomos_worker
              USING (case_id=nomos_cid() AND (can_access_case(case_id,'viewer') OR worker_has_case(case_id)));
        """)
    for table in ("document", "document_version", "ingestion_job"):
        op.execute(f"""
            CREATE POLICY {table}_write ON {table} FOR INSERT TO nomos_app
              WITH CHECK (case_id=nomos_cid() AND can_access_case(case_id,'editor'));
            CREATE POLICY {table}_update ON {table} FOR UPDATE TO nomos_app,nomos_worker
              USING (case_id=nomos_cid() AND (can_access_case(case_id,'editor') OR worker_has_case(case_id)))
              WITH CHECK (case_id=nomos_cid() AND (can_access_case(case_id,'editor') OR worker_has_case(case_id)));
        """)
    for table in ("document_page", "private_chunk"):
        op.execute(f"""
            CREATE POLICY {table}_write ON {table} FOR INSERT TO nomos_worker
              WITH CHECK (case_id=nomos_cid() AND worker_has_case(case_id));
        """)
    op.execute("""
        GRANT SELECT,INSERT,UPDATE ON document,document_version,ingestion_job TO nomos_app;
        GRANT SELECT ON document_page,private_chunk TO nomos_app;
        GRANT SELECT,UPDATE ON document,document_version,ingestion_job TO nomos_worker;
        GRANT SELECT,INSERT ON document_page,private_chunk TO nomos_worker;
        GRANT EXECUTE ON FUNCTION can_access_case(uuid,text) TO nomos_worker;
        CREATE FUNCTION guard_document_version() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF (NEW.case_id,NEW.document_id,NEW.version_no,NEW.original_name,NEW.media_type,
              NEW.blob_key,NEW.source_sha256,NEW.byte_size)
             IS DISTINCT FROM
             (OLD.case_id,OLD.document_id,OLD.version_no,OLD.original_name,OLD.media_type,
              OLD.blob_key,OLD.source_sha256,OLD.byte_size) THEN
            RAISE EXCEPTION 'document source fields are immutable';
          END IF;
          IF OLD.processing_status IN ('ready','partial','cancelled') THEN
            RAISE EXCEPTION 'published document versions are immutable';
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER document_version_guard BEFORE UPDATE ON document_version
          FOR EACH ROW EXECUTE FUNCTION guard_document_version();
    """)
    op.execute("""
        CREATE FUNCTION claim_next_document_job()
        RETURNS TABLE(job_id uuid,case_id uuid,version_id uuid,lease_token uuid)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        BEGIN
          RETURN QUERY
          WITH picked AS (
            SELECT j.id FROM ingestion_job j JOIN legal_case c ON c.id=j.case_id
            WHERE c.status='active' AND j.attempts<3
              AND (j.status='queued' OR (j.status='processing' AND j.lease_until<now()))
            ORDER BY j.created_at FOR UPDATE OF j SKIP LOCKED LIMIT 1
          )
          UPDATE ingestion_job j SET status='processing',attempts=j.attempts+1,
            lease_token=gen_random_uuid(),lease_until=now()+interval '60 minutes',updated_at=now()
          FROM picked WHERE j.id=picked.id
          RETURNING j.id,j.case_id,j.version_id,j.lease_token;
        END $$;
        REVOKE ALL ON FUNCTION claim_next_document_job() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION claim_next_document_job() TO nomos_worker;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION claim_next_document_job(), worker_has_case(uuid)")
    op.execute("DROP TABLE private_chunk,ingestion_job,document_page")
    op.execute("ALTER TABLE document DROP CONSTRAINT document_current_version_fk")
    op.execute("DROP TABLE document_version,document")
    op.execute("DROP FUNCTION guard_document_version()")
