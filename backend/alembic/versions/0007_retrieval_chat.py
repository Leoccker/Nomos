"""Versioned pgvector indexes and encrypted case conversation.

Revision ID: 0007_retrieval_chat
Revises: 0006_stage23_hardening
"""

from alembic import op

revision = "0007_retrieval_chat"
down_revision = "0006_stage23_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE retrieval_index (
          id uuid PRIMARY KEY,
          source_sha256 char(64) NOT NULL,
          embedding_model text NOT NULL,
          embedding_revision text NOT NULL,
          chunker_version text NOT NULL,
          dimension integer NOT NULL CHECK (dimension=1024),
          active boolean NOT NULL DEFAULT false,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE(source_sha256,embedding_model,embedding_revision,chunker_version)
        );
        CREATE UNIQUE INDEX one_active_retrieval_index ON retrieval_index(active) WHERE active;
        CREATE TABLE public_chunk (
          id uuid PRIMARY KEY,
          index_id uuid NOT NULL REFERENCES retrieval_index(id),
          provision_version_id bigint NOT NULL REFERENCES provision_version(id),
          chunk_no integer NOT NULL CHECK (chunk_no>0),
          text text NOT NULL,
          content_sha256 char(64) NOT NULL,
          embedding vector(1024) NOT NULL,
          UNIQUE(index_id,provision_version_id,chunk_no)
        );
        CREATE INDEX public_chunk_vector ON public_chunk USING hnsw (embedding vector_cosine_ops);
        CREATE INDEX public_chunk_fts ON public_chunk USING gin (to_tsvector('portuguese',text));
        GRANT SELECT ON retrieval_index,public_chunk TO nomos_app;

        ALTER TABLE private_chunk ADD COLUMN chunk_no integer NOT NULL DEFAULT 1;
        ALTER TABLE private_chunk DROP CONSTRAINT private_chunk_version_id_page_no_key;
        ALTER TABLE private_chunk ADD CONSTRAINT private_chunk_version_page_no_key
          UNIQUE(version_id,page_no,chunk_no);
        CREATE TABLE private_vector (
          id uuid PRIMARY KEY,
          case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
          chunk_id uuid NOT NULL REFERENCES private_chunk(id) ON DELETE CASCADE,
          embedding_model text NOT NULL,
          embedding_revision text NOT NULL,
          embedding vector(1024) NOT NULL,
          UNIQUE(chunk_id,embedding_model,embedding_revision)
        );
        CREATE INDEX private_vector_case ON private_vector(case_id);
        CREATE INDEX private_vector_hnsw ON private_vector USING hnsw (embedding vector_cosine_ops);
        ALTER TABLE private_vector ENABLE ROW LEVEL SECURITY;
        ALTER TABLE private_vector FORCE ROW LEVEL SECURITY;
        CREATE POLICY private_vector_read ON private_vector FOR SELECT TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'viewer'));
        CREATE POLICY private_vector_insert ON private_vector FOR INSERT TO nomos_worker
          WITH CHECK (case_id=nomos_cid() AND worker_has_case(case_id));
        CREATE POLICY private_vector_app_insert ON private_vector FOR INSERT TO nomos_app
          WITH CHECK (case_id=nomos_cid() AND can_access_case(case_id,'viewer'));
        GRANT SELECT,INSERT ON private_vector TO nomos_app;
        GRANT INSERT ON private_vector TO nomos_worker;

        CREATE TABLE chat_message (
          id uuid PRIMARY KEY,
          case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
          actor_id uuid NOT NULL REFERENCES app_user(id),
          mode text NOT NULL CHECK (mode IN ('pergunta','situacao')),
          status text NOT NULL CHECK (status IN ('answered','evidence_only','insufficient_basis','error')),
          question_ciphertext bytea NOT NULL,
          response_ciphertext bytea NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX chat_message_case_time ON chat_message(case_id,created_at DESC);
        CREATE TABLE chat_citation (
          id uuid PRIMARY KEY,
          case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
          message_id uuid NOT NULL REFERENCES chat_message(id) ON DELETE CASCADE,
          source_type text NOT NULL CHECK (source_type IN ('legislation','case_document')),
          citation_ciphertext bytea NOT NULL
        );
        CREATE INDEX chat_citation_message ON chat_citation(message_id);
        CREATE TABLE chat_feedback (
          id uuid PRIMARY KEY,
          case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
          message_id uuid NOT NULL REFERENCES chat_message(id) ON DELETE CASCADE,
          actor_id uuid NOT NULL REFERENCES app_user(id),
          vote text NOT NULL CHECK (vote IN ('useful','not_useful')),
          message_status text NOT NULL CHECK (message_status IN ('answered','evidence_only','insufficient_basis','error')),
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE(message_id,actor_id)
        );
    """)
    for table in ("chat_message", "chat_citation", "chat_feedback"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY {table}_read ON {table} FOR SELECT TO nomos_app
              USING (case_id=nomos_cid() AND can_access_case(case_id,'viewer'));
        """)
    op.execute("""
        CREATE POLICY chat_message_insert ON chat_message FOR INSERT TO nomos_app
          WITH CHECK (case_id=nomos_cid() AND actor_id=nomos_uid()
                      AND can_access_case(case_id,'editor'));
        CREATE POLICY chat_citation_insert ON chat_citation FOR INSERT TO nomos_app
          WITH CHECK (case_id=nomos_cid() AND can_access_case(case_id,'editor'));
        CREATE POLICY chat_feedback_insert ON chat_feedback FOR INSERT TO nomos_app
          WITH CHECK (case_id=nomos_cid() AND actor_id=nomos_uid()
                      AND can_access_case(case_id,'viewer'));
        GRANT SELECT,INSERT ON chat_message,chat_citation,chat_feedback TO nomos_app;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE chat_feedback,chat_citation,chat_message,private_vector")
    op.execute("ALTER TABLE private_chunk DROP CONSTRAINT private_chunk_version_page_no_key")
    op.execute("ALTER TABLE private_chunk DROP COLUMN chunk_no")
    op.execute("ALTER TABLE private_chunk ADD CONSTRAINT private_chunk_version_id_page_no_key UNIQUE(version_id,page_no)")
    op.execute("DROP TABLE public_chunk,retrieval_index")
