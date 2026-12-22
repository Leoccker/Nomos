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
    # "<id>" is a deleted case; "<id> message" is a message of a deleted chat.
    lines = [line.split() for line in path.read_text().splitlines() if line.strip()]
    case_ids = {UUID(parts[0]) for parts in lines if len(parts) == 1}
    message_ids = [UUID(parts[0]) for parts in lines if parts[1:] == ["message"]]
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        for case_id in case_ids:
            directory = blob_root() / str(case_id)
            if directory.exists():
                shutil.rmtree(directory)
            conn.execute(text("DELETE FROM legal_case WHERE id=:id"), {"id": case_id})
        conn.execute(text("DELETE FROM chat_message WHERE id = ANY(:ids)"), {"ids": message_ids})
        # A restored backup older than migration 0016 has no chat table until migrate runs.
        if conn.execute(text("SELECT to_regclass('chat')")).scalar_one() is not None:
            conn.execute(text("DELETE FROM chat c WHERE NOT EXISTS (SELECT 1 FROM chat_message WHERE chat_id=c.id)"))
    print(f"Replayed {len(case_ids) + len(message_ids)} deletion tombstones")


if __name__ == "__main__":
    main()
