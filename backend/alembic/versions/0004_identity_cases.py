"""Identity, sessions, isolated cases, memberships and minimal audit.

Revision ID: 0004_identity_cases
Revises: 0003_source_status
"""

from alembic import op

revision = "0004_identity_cases"
down_revision = "0003_source_status"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE app_user (
            id uuid PRIMARY KEY,
            email text NOT NULL UNIQUE,
            password_hash text NOT NULL,
            active boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE auth_session (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
            token_hash char(64) NOT NULL UNIQUE,
            expires_at timestamptz NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX auth_session_user ON auth_session(user_id);
        CREATE TABLE password_reset_token (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
            token_hash char(64) NOT NULL UNIQUE,
            expires_at timestamptz NOT NULL,
            used_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE legal_case (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES app_user(id),
            title text NOT NULL CHECK (length(title) BETWEEN 1 AND 180),
            is_confidential boolean NOT NULL DEFAULT true,
            status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','deleting','deletion_failed')),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE case_member (
            case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
            role text NOT NULL CHECK (role IN ('owner','editor','viewer')),
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (case_id,user_id)
        );
        CREATE INDEX case_member_user ON case_member(user_id,case_id);
        CREATE TABLE audit_event (
            id uuid PRIMARY KEY,
            case_id uuid NOT NULL REFERENCES legal_case(id) ON DELETE CASCADE,
            actor_id uuid NOT NULL REFERENCES app_user(id),
            operation text NOT NULL,
            outcome text NOT NULL CHECK (outcome IN ('ok','denied','failed')),
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX audit_event_case_time ON audit_event(case_id,created_at DESC);
        CREATE TABLE deletion_ledger (
            case_id uuid PRIMARY KEY,
            actor_id uuid NOT NULL REFERENCES app_user(id),
            deleted_at timestamptz NOT NULL DEFAULT now()
        );
    """)
    op.execute("""
        CREATE FUNCTION nomos_uid() RETURNS uuid LANGUAGE sql STABLE
        AS $$ SELECT nullif(current_setting('nomos.user_id',true),'')::uuid $$;
        CREATE FUNCTION nomos_cid() RETURNS uuid LANGUAGE sql STABLE
        AS $$ SELECT nullif(current_setting('nomos.case_id',true),'')::uuid $$;
        CREATE FUNCTION can_access_case(target uuid, required_role text DEFAULT 'viewer') RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
            SELECT EXISTS (
                SELECT 1 FROM legal_case c
                WHERE c.id=target AND c.status='active' AND nomos_uid() IS NOT NULL
                  AND (c.owner_id=nomos_uid() OR EXISTS (
                      SELECT 1 FROM case_member m
                      WHERE m.case_id=c.id AND m.user_id=nomos_uid()
                        AND (m.role='owner' OR required_role='viewer'
                             OR (required_role='editor' AND m.role='editor'))
                  ))
            )
        $$;
        REVOKE ALL ON FUNCTION can_access_case(uuid,text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION nomos_uid(),nomos_cid(),can_access_case(uuid,text) TO nomos_app;
    """)
    for table in ("legal_case", "case_member", "audit_event"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY legal_case_read ON legal_case FOR SELECT TO nomos_app
          USING (can_access_case(id,'viewer') AND (nomos_cid() IS NULL OR nomos_cid()=id));
        CREATE POLICY legal_case_insert ON legal_case FOR INSERT TO nomos_app
          WITH CHECK (owner_id=nomos_uid() AND id=nomos_cid() AND status='active');
        CREATE POLICY legal_case_update ON legal_case FOR UPDATE TO nomos_app
          USING (id=nomos_cid() AND can_access_case(id,'owner'))
          WITH CHECK (id=nomos_cid() AND can_access_case(id,'owner'));
        CREATE POLICY case_member_read ON case_member FOR SELECT TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'viewer'));
        CREATE POLICY case_member_insert ON case_member FOR INSERT TO nomos_app
          WITH CHECK (case_id=nomos_cid() AND can_access_case(case_id,'owner'));
        CREATE POLICY case_member_update ON case_member FOR UPDATE TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'owner'))
          WITH CHECK (case_id=nomos_cid() AND can_access_case(case_id,'owner'));
        CREATE POLICY case_member_delete ON case_member FOR DELETE TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'owner'));
        CREATE POLICY audit_read ON audit_event FOR SELECT TO nomos_app
          USING (case_id=nomos_cid() AND can_access_case(case_id,'owner'));
        CREATE POLICY audit_insert ON audit_event FOR INSERT TO nomos_app
          WITH CHECK (case_id=nomos_cid() AND actor_id=nomos_uid() AND can_access_case(case_id,'viewer'));
        GRANT SELECT,INSERT,UPDATE ON legal_case TO nomos_app;
        GRANT SELECT,INSERT,UPDATE,DELETE ON case_member TO nomos_app;
        GRANT SELECT,INSERT ON audit_event TO nomos_app;
        GRANT SELECT ON app_user TO nomos_auth;
        GRANT SELECT,UPDATE ON app_user TO nomos_auth;
        GRANT SELECT,INSERT,DELETE ON auth_session TO nomos_auth;
        GRANT SELECT,INSERT,UPDATE ON password_reset_token TO nomos_auth;
    """)
    op.execute("""
        CREATE FUNCTION begin_case_delete(target uuid) RETURNS boolean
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
        CREATE FUNCTION fail_case_delete(target uuid) RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        BEGIN
          UPDATE legal_case SET status='deletion_failed',updated_at=now()
          WHERE id=target AND owner_id=nomos_uid() AND status='deleting';
        END $$;
        CREATE FUNCTION finish_case_delete(target uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        DECLARE owner uuid;
        BEGIN
          SELECT owner_id INTO owner FROM legal_case WHERE id=target FOR UPDATE;
          IF owner IS NULL THEN
            RETURN EXISTS(SELECT 1 FROM deletion_ledger WHERE case_id=target AND actor_id=nomos_uid());
          END IF;
          IF owner<>nomos_uid() OR (SELECT status FROM legal_case WHERE id=target)<>'deleting' THEN
            RAISE EXCEPTION 'case not ready for deletion' USING ERRCODE='42501';
          END IF;
          DELETE FROM legal_case WHERE id=target;
          INSERT INTO deletion_ledger(case_id,actor_id) VALUES(target,owner) ON CONFLICT DO NOTHING;
          RETURN true;
        END $$;
        REVOKE ALL ON FUNCTION begin_case_delete(uuid),fail_case_delete(uuid),finish_case_delete(uuid) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION begin_case_delete(uuid),fail_case_delete(uuid),finish_case_delete(uuid) TO nomos_app;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION finish_case_delete(uuid), fail_case_delete(uuid), begin_case_delete(uuid)")
    op.execute("DROP FUNCTION can_access_case(uuid,text), nomos_cid(), nomos_uid()")
    op.execute("DROP TABLE deletion_ledger, audit_event, case_member, legal_case, password_reset_token, auth_session, app_user")
