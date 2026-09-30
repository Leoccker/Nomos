"""Create or update runtime roles before migrations, including existing volumes."""

import os

import psycopg
from psycopg import sql


def main() -> None:
    dsn = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(dsn) as connection:
        with connection.cursor() as cursor:
            for role, variable in (
                ("nomos_app", "NOMOS_APP_PASSWORD"),
                ("nomos_auth", "NOMOS_AUTH_PASSWORD"),
                ("nomos_worker", "NOMOS_WORKER_PASSWORD"),
            ):
                password = os.environ[variable]
                cursor.execute("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=%s)", (role,))
                if not cursor.fetchone()[0]:
                    cursor.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION").format(sql.Identifier(role)))
                cursor.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))
                cursor.execute(sql.SQL("GRANT CONNECT ON DATABASE nomos TO {}").format(sql.Identifier(role)))
                cursor.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role)))


if __name__ == "__main__":
    main()
