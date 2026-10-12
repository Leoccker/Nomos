"""Case-scoped list of constitutional provisions saved from chat sources."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

from nomos.ingestion.constitution import ADCT_URN, CF_URN
from nomos.security.auth import current_context
from nomos.security.context import RequestContext, audit, require_case, transaction

router = APIRouter(prefix="/api/v1/cases/{case_id}/laws", tags=["laws"])


class AddLaw(BaseModel):
    source_version_id: int


def _laws(conn, case_id: UUID, provision_id: int | None = None):
    return conn.execute(text("""
        SELECT CASE n.urn WHEN :cf_urn THEN 'cf' ELSE 'adct' END AS norm,
            p.urn,p.article_ref,pv.heading_path,cl.source_version_id,cl.content_sha256,
            pv.source_status,LEFT(pv.text,320) AS excerpt,cl.created_at
        FROM case_law cl JOIN provision p ON p.id=cl.provision_id
        JOIN provision_version pv ON pv.id=cl.source_version_id
        JOIN norm n ON n.id=p.norm_id
        WHERE cl.case_id=:case AND (CAST(:provision AS bigint) IS NULL OR cl.provision_id=:provision)
        ORDER BY cl.created_at DESC
    """), {"case": case_id, "provision": provision_id, "cf_urn": CF_URN}).mappings()


@router.get("")
def list_laws(case_id: UUID, context: RequestContext = Depends(current_context)) -> list[dict]:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        audit(conn, context, case_id, "law.list")
        return [dict(row) for row in _laws(conn, case_id)]


@router.post("")
def add_law(case_id: UUID, body: AddLaw, context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        found = conn.execute(text("""
            SELECT pv.provision_id,pv.content_sha256 FROM provision_version pv
            JOIN provision p ON p.id=pv.provision_id JOIN norm n ON n.id=p.norm_id
            WHERE pv.id=:id AND n.urn IN (:cf_urn,:adct_urn)
        """), {"id": body.source_version_id, "cf_urn": CF_URN, "adct_urn": ADCT_URN}).one_or_none()
        if found is None:
            raise HTTPException(404, "Article version not found")
        conn.execute(text("""
            INSERT INTO case_law(case_id,provision_id,source_version_id,content_sha256,added_by)
            VALUES(:case,:provision,:version,:hash,:user) ON CONFLICT (case_id,provision_id) DO NOTHING
        """), {"case": case_id, "provision": found.provision_id, "version": body.source_version_id,
               "hash": found.content_sha256, "user": context.user_id})
        audit(conn, context, case_id, "law.add")
        return dict(next(iter(_laws(conn, case_id, found.provision_id))))


@router.delete("/{source_version_id}", status_code=204)
def remove_law(case_id: UUID, source_version_id: int, context: RequestContext = Depends(current_context)) -> None:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        result = conn.execute(text("DELETE FROM case_law WHERE case_id=:case AND source_version_id=:version"),
                              {"case": case_id, "version": source_version_id})
        if not result.rowcount:
            raise HTTPException(404, "Law not found")
        audit(conn, context, case_id, "law.remove")
