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
    case_ids = {UUID(line.strip().split()[0]) for line in path.read_text().splitlines() if line.strip()}
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        for case_id in case_ids:
            directory = blob_root() / str(case_id)
            if directory.exists():
                shutil.rmtree(directory)
            conn.execute(text("DELETE FROM legal_case WHERE id=:id"), {"id": case_id})
    print(f"Replayed {len(case_ids)} deletion tombstones")


if __name__ == "__main__":
    main()
