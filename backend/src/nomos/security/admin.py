"""Operator-only user creation, plan change and one-time account recovery."""

import argparse
from datetime import datetime, timedelta, timezone
import getpass
import os
import secrets
import sys
from uuid import uuid4

from sqlalchemy import create_engine, text

from nomos.security.auth import hash_password, hash_secret


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("create-user", "issue-reset", "set-plan"):
        sub = commands.add_parser(command)
        sub.add_argument("--email", required=True)
        if command == "create-user":
            sub.add_argument("--password-stdin", action="store_true")
        if command == "set-plan":
            sub.add_argument("--plan", required=True)
    args = parser.parse_args()
    email = args.email.strip().lower()
    if not email or "@" not in email:
        parser.error("invalid email")
    engine = create_engine(os.environ["DATABASE_URL"])
    if args.command == "create-user":
        password = sys.stdin.readline().rstrip("\n") if args.password_stdin else getpass.getpass("Password: ")
        password_hash = hash_password(password)
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO app_user(id,email,password_hash) VALUES(:id,:email,:hash)"),
                         {"id": uuid4(), "email": email, "hash": password_hash})
        print("User created")
    elif args.command == "set-plan":
        with engine.begin() as conn:
            changed = conn.execute(text("UPDATE app_user SET plan=:plan WHERE email=:email "
                                        "AND EXISTS (SELECT 1 FROM plan WHERE key=:plan)"),
                                   {"plan": args.plan, "email": email}).rowcount
        if not changed:
            parser.error("user or plan not found")
        print("Plan changed")
    else:
        token = secrets.token_urlsafe(36)
        with engine.begin() as conn:
            user_id = conn.execute(text("SELECT id FROM app_user WHERE email=:email AND active"),
                                   {"email": email}).scalar_one_or_none()
            if user_id is None:
                parser.error("user not found")
            conn.execute(text("INSERT INTO password_reset_token(id,user_id,token_hash,expires_at) "
                              "VALUES(:id,:user_id,:hash,:expires)"),
                         {"id": uuid4(), "user_id": user_id, "hash": hash_secret(token),
                          "expires": datetime.now(timezone.utc) + timedelta(minutes=30)})
        print(token)


if __name__ == "__main__":
    main()
