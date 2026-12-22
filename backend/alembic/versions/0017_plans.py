"""Plans with a daily and a monthly question quota per user, counted in the database.

Revision ID: 0017_plans
Revises: 0016_case_chats
"""

from alembic import op

revision = "0017_plans"
down_revision = "0016_case_chats"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE plan (
          key text PRIMARY KEY,
          name text NOT NULL,
          daily_questions integer NOT NULL CHECK (daily_questions>0),
          monthly_questions integer NOT NULL CHECK (monthly_questions>=daily_questions)
        );
        INSERT INTO plan VALUES
          ('essencial','Essencial',25,300),
          ('profissional','Profissional',70,1000),
          ('escritorio','Escritório',180,3000);
        -- Accounts that already exist keep the highest quota; new ones start at the lowest.
        ALTER TABLE app_user ADD COLUMN plan text NOT NULL DEFAULT 'escritorio' REFERENCES plan(key);
        ALTER TABLE app_user ALTER COLUMN plan SET DEFAULT 'essencial';
        CREATE TABLE chat_usage (
          user_id uuid NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
          day date NOT NULL,
          questions integer NOT NULL,
          PRIMARY KEY (user_id,day)
        );
        -- Counts one question of the current user, or returns the quota that is already spent.
        -- The app has no grant on the tables, so it can neither read nor reset a quota.
        CREATE FUNCTION spend_question() RETURNS TABLE(plan_name text, period text, quota integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        DECLARE
          today date := (now() AT TIME ZONE 'America/Sao_Paulo')::date;
          current_plan plan%ROWTYPE;
          used_today bigint;
          used_month bigint;
        BEGIN
          -- The row lock makes parallel questions of one user count one at a time.
          SELECT p.* INTO STRICT current_plan FROM app_user u JOIN plan p ON p.key=u.plan
            WHERE u.id=nomos_uid() FOR NO KEY UPDATE OF u;
          SELECT coalesce(sum(questions) FILTER (WHERE day=today),0),coalesce(sum(questions),0)
            INTO used_today,used_month FROM chat_usage
            WHERE user_id=nomos_uid() AND day>=date_trunc('month',today)::date;
          IF used_month>=current_plan.monthly_questions THEN
            RETURN QUERY SELECT current_plan.name,'month',current_plan.monthly_questions;
          ELSIF used_today>=current_plan.daily_questions THEN
            RETURN QUERY SELECT current_plan.name,'day',current_plan.daily_questions;
          ELSE
            INSERT INTO chat_usage VALUES(nomos_uid(),today,1)
              ON CONFLICT (user_id,day) DO UPDATE SET questions=chat_usage.questions+1;
          END IF;
        END $$;
        REVOKE ALL ON FUNCTION spend_question() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION spend_question() TO nomos_app;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION spend_question()")
    op.execute("DROP TABLE chat_usage")
    op.execute("ALTER TABLE app_user DROP COLUMN plan")
    op.execute("DROP TABLE plan")
