"""Several saved chats per case; the existing conversation becomes the first one.

Revision ID: 0016_case_chats
Revises: 0015_norm_unchecked
"""

from alembic import op

revision = "0016_case_chats"
down_revision = "0015_norm_unchecked"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE chat (
          id uuid PRIMARY KEY,
          case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE(id,case_id)
        );
        CREATE INDEX chat_case_time ON chat(case_id,updated_at DESC);
        ALTER TABLE chat_message ADD COLUMN chat_id uuid;
        INSERT INTO chat(id,case_id,created_at,updated_at)
          SELECT gen_random_uuid(),case_id,min(created_at),max(created_at) FROM chat_message GROUP BY case_id;
        UPDATE chat_message m SET chat_id=c.id FROM chat c WHERE c.case_id=m.case_id;
        ALTER TABLE chat_message ALTER COLUMN chat_id SET NOT NULL;
        -- The pair keeps a message from ever joining a chat of another case.
        ALTER TABLE chat_message ADD CONSTRAINT chat_message_chat_fk
          FOREIGN KEY (chat_id,case_id) REFERENCES chat(id,case_id) ON DELETE CASCADE;
        CREATE INDEX chat_message_chat_time ON chat_message(chat_id,created_at);
        ALTER TABLE chat ENABLE ROW LEVEL SECURITY;
        ALTER TABLE chat FORCE ROW LEVEL SECURITY;
        CREATE POLICY chat_read ON chat FOR SELECT TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'viewer'));
        CREATE POLICY chat_insert ON chat FOR INSERT TO nomos_app
          WITH CHECK (case_id=nomos_cid() AND can_access_case(case_id,'editor'));
        CREATE POLICY chat_update ON chat FOR UPDATE TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'editor'))
          WITH CHECK (case_id=nomos_cid() AND can_access_case(case_id,'editor'));
        CREATE POLICY chat_delete ON chat FOR DELETE TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'editor'));
        GRANT SELECT,INSERT,UPDATE(updated_at),DELETE ON chat TO nomos_app;
    """)


def downgrade() -> None:
    # Every message stays: the chats of a case become one conversation again.
    op.execute("ALTER TABLE chat_message DROP COLUMN chat_id")
    op.execute("DROP TABLE chat")
