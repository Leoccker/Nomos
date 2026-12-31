"""Case, document, chat and account deletion: persist the tombstone before removing the rows, so no backup brings them back."""

import fcntl
import os
from pathlib import Path
import shutil
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from nomos.security.context import RequestContext, audit, require_case, transaction
from nomos.security.crypto import blob_path, blob_root

CHAT_GONE = "Este chat não existe mais."
DOCUMENT_GONE = "Este documento não existe mais."


def _append_tombstone(lines: str) -> None:
    path = Path(os.environ.get("NOMOS_LEDGER_PATH", "/app/deletion_ledger/deletions.log"))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        # A broken line would stop reconcile, and with it the API: one writer at a time, all of it or nothing.
        fcntl.flock(fd, fcntl.LOCK_EX)
        size, data = os.fstat(fd).st_size, lines.encode()
        try:
            while data:
                data = data[os.write(fd, data):]
            os.fsync(fd)
        except OSError:
            os.ftruncate(fd, size)
            raise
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
        _append_tombstone(f"{case_id}\n")
        with transaction(context=context, case_id=case_id) as conn:
            conn.execute(text("SELECT finish_case_delete(:id)"), {"id": case_id})
    except Exception:
        with transaction(context=context, case_id=case_id) as conn:
            conn.execute(text("SELECT fail_case_delete(:id)"), {"id": case_id})
        raise


def delete_chat(context: RequestContext, case_id: UUID, chat_id: UUID) -> None:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        target = {"chat": chat_id, "case": case_id}
        # The lock keeps an answer being saved from adding a message that would miss the tombstone.
        if conn.execute(text("SELECT id FROM chat WHERE id=:chat AND case_id=:case FOR UPDATE"),
                        target).scalar_one_or_none() is None:
            raise HTTPException(404, CHAT_GONE)
        messages = conn.execute(text("SELECT id FROM chat_message WHERE chat_id=:chat AND case_id=:case"),
                                target).scalars().all()
        # Message ids, not the chat id: a backup older than migration 0016 has the messages but not the chat.
        _append_tombstone("".join(f"{message} message\n" for message in messages))
        # Messages, citations and feedback go with the chat by cascade; the audit keeps only the event.
        conn.execute(text("DELETE FROM chat WHERE id=:chat AND case_id=:case"), target)
        audit(conn, context, case_id, "chat.delete")


def delete_document(context: RequestContext, case_id: UUID, document_id: UUID) -> None:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        target = {"document": document_id, "case": case_id}
        # The lock keeps a new version or an extraction in progress from adding what would miss the tombstone.
        if conn.execute(text("SELECT id FROM document WHERE id=:document AND case_id=:case FOR UPDATE"),
                        target).scalar_one_or_none() is None:
            raise HTTPException(404, DOCUMENT_GONE)
        versions = conn.execute(text("SELECT id FROM document_version WHERE document_id=:document AND case_id=:case"),
                                target).scalars().all()
        # Version ids, not the document id: they also name the files that a restored backup brings back.
        _append_tombstone("".join(f"{version} version\n" for version in versions))
        for version in versions:
            blob_path(str(case_id), str(version)).unlink(missing_ok=True)
        # Versions, pages, search text, vectors and jobs go with the document by cascade.
        conn.execute(text("DELETE FROM document WHERE id=:document AND case_id=:case"), target)
        audit(conn, context, case_id, "document.delete")


def delete_account(context: RequestContext) -> None:
    with transaction(context=context) as conn:
        cases = conn.execute(text("SELECT owned_case_ids()")).scalars().all()
    for case_id in cases:
        delete_case(context, case_id)
    with transaction(context=context) as conn:
        if not conn.execute(text("SELECT close_account()")).scalar_one():
            raise HTTPException(409, "Um caso foi criado durante a exclusão. Tente de novo.")
        _append_tombstone(f"{context.user_id} account\n")
