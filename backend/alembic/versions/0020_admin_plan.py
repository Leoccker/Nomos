"""Administrator plan, without question quotas.

Revision ID: 0020_admin_plan
Revises: 0019_vigencia
"""

from alembic import op

revision = "0020_admin_plan"
down_revision = "0019_vigencia"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A NULL quota never blocks: in spend_question(), used>=NULL is not true, so the question is counted and accepted.
    op.execute("""
        ALTER TABLE plan ALTER COLUMN daily_questions DROP NOT NULL,
                         ALTER COLUMN monthly_questions DROP NOT NULL,
                         ADD CONSTRAINT plan_quotas_both_or_none
                           CHECK ((daily_questions IS NULL) = (monthly_questions IS NULL));
        INSERT INTO plan VALUES ('administrador','Administrador',NULL,NULL);
    """)


def downgrade() -> None:
    op.execute("""
        UPDATE app_user SET plan='escritorio' WHERE plan='administrador';
        DELETE FROM plan WHERE key='administrador';
        ALTER TABLE plan DROP CONSTRAINT plan_quotas_both_or_none,
                         ALTER COLUMN daily_questions SET NOT NULL,
                         ALTER COLUMN monthly_questions SET NOT NULL;
    """)
