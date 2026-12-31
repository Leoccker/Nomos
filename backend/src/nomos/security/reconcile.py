"""Replay the deletion tombstone before an API may serve restored backups."""

import os
from pathlib import Path
import shutil
from uuid import UUID

from sqlalchemy import create_engine, text
from nomos.security.crypto import blob_root


def main() -> None:
    path = Path(os.environ["NOMOS_LEDGER_PATH"])
    if not path.exists():
        return
    # "<id>" is a deleted case; "<id> message" is a message of a deleted chat;
    # "<id> version" is a version of a deleted document; "<id> account" is a closed account.
    lines = [line.split() for line in path.read_text().splitlines() if line.strip()]
    case_ids = {UUID(parts[0]) for parts in lines if len(parts) == 1}
    message_ids, version_ids, user_ids = ([UUID(parts[0]) for parts in lines if parts[1:] == [kind]]
                                          for kind in ("message", "version", "account"))
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        for case_id in case_ids:
            directory = blob_root() / str(case_id)
            if directory.exists():
                shutil.rmtree(directory)
            conn.execute(text("DELETE FROM legal_case WHERE id=:id"), {"id": case_id})
        conn.execute(text("DELETE FROM chat_message WHERE id = ANY(:ids)"), {"ids": message_ids})
        for version_id in version_ids:
            for file in blob_root().glob(f"*/{version_id}.enc"):
                file.unlink()
        conn.execute(text("DELETE FROM document WHERE id IN "
                          "(SELECT document_id FROM document_version WHERE id = ANY(:ids))"), {"ids": version_ids})
        for user_id in user_ids:
            conn.execute(text("SELECT set_config('nomos.user_id',:value,true)"), {"value": str(user_id)})
            # Stopping here would keep the API down, so a leftover case is only reported.
            if not conn.execute(text("SELECT close_account()")).scalar_one():
                print(f"WARNING: closed account {user_id} still owns a case")
        # A restored backup older than migration 0016 has no chat table until migrate runs.
        if conn.execute(text("SELECT to_regclass('chat')")).scalar_one() is not None:
            conn.execute(text("DELETE FROM chat c WHERE NOT EXISTS (SELECT 1 FROM chat_message WHERE chat_id=c.id)"))
    print(f"Replayed {len(case_ids) + len(message_ids) + len(version_ids) + len(user_ids)} deletion tombstones")


if __name__ == "__main__":
    main()
