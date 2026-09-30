"""Case deletion: block access, erase blobs, persist tombstone, remove rows."""

import os
from pathlib import Path
import shutil
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from nomos.security.context import RequestContext, transaction
from nomos.security.crypto import blob_root


def _append_tombstone(case_id: UUID) -> None:
    path = Path(os.environ.get("NOMOS_LEDGER_PATH", "/app/deletion_ledger/deletions.log"))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, f"{case_id}\n".encode())
        os.fsync(fd)
    finally:
        os.close(fd)


def delete_case(context: RequestContext, case_id: UUID) -> None:
    with transaction(context=context, case_id=case_id) as conn:
        exists = conn.execute(text("SELECT begin_case_delete(:id)"), {"id": case_id}).scalar_one()
        if not exists:
            raise HTTPException(404, "Case not found")
    try:
        directory = blob_root() / str(case_id)
        if directory.exists():
            shutil.rmtree(directory)
        _append_tombstone(case_id)
        with transaction(context=context, case_id=case_id) as conn:
            conn.execute(text("SELECT finish_case_delete(:id)"), {"id": case_id})
    except Exception:
        with transaction(context=context, case_id=case_id) as conn:
            conn.execute(text("SELECT fail_case_delete(:id)"), {"id": case_id})
        raise
