"""Immutable request identity and transaction-scoped PostgreSQL RLS context."""

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError

from nomos.db import get_engine


@dataclass(frozen=True)
class RequestContext:
    user_id: UUID
    session_id: UUID


@contextmanager
def transaction(*, context: RequestContext, case_id: UUID | None = None) -> Iterator[Connection]:
    with get_engine().begin() as connection:
        connection.execute(text("SELECT set_config('nomos.user_id',:value,true)"), {"value": str(context.user_id)})
        connection.execute(text("SELECT set_config('nomos.case_id',:value,true)"), {"value": str(case_id) if case_id else ""})
        yield connection


def require_case(connection: Connection, case_id: UUID, role: str = "viewer") -> None:
    row = connection.execute(text("SELECT can_access_case(:id,:role)"), {"id": case_id, "role": role}).scalar_one()
    if row:
        return
    actor = connection.execute(text("SELECT nomos_uid()" )).scalar_one()
    if actor is not None:
        try:
            # This independent transaction survives the caller's rejected request rollback.
            with get_engine().begin() as log_connection:
                log_connection.execute(text("SELECT set_config('nomos.user_id',:value,true)"),
                                       {"value": str(actor)})
                log_connection.execute(text("SELECT log_case_denial(:id)"), {"id": case_id})
        except SQLAlchemyError:
            pass
    visible = connection.execute(text("SELECT can_access_case(:id,'viewer')"), {"id": case_id}).scalar_one()
    if visible:
        raise HTTPException(status_code=403, detail="Insufficient case role")
    raise HTTPException(status_code=404, detail="Case not found")


def audit(connection: Connection, context: RequestContext, case_id: UUID, operation: str) -> None:
    connection.execute(text("""
        INSERT INTO audit_event(id,case_id,actor_id,operation,outcome)
        VALUES(gen_random_uuid(),:case_id,:actor_id,:operation,'ok')
    """), {"case_id": case_id, "actor_id": context.user_id, "operation": operation})
