"""Case-scoped list of legal provisions saved from chat sources."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomos.ingestion.norms import norm_of, urns
from nomos.security.auth import current_context
from nomos.security.crypto import decrypt, encrypt
from nomos.security.context import RequestContext, audit, require_case, transaction

router = APIRouter(prefix="/api/v1/cases/{case_id}/laws", tags=["laws"])


class AddLaw(BaseModel):
    source_version_id: int
    # Index among the non-blank lines of the version text; that line is appended to the note.
    fragment: int | None = Field(default=None, ge=0)


class LawNote(BaseModel):
    note: str = Field(max_length=2000)


def _note_context(case_id: UUID, provision_id: int) -> bytes:
    return f"case_law:{case_id}:{provision_id}".encode()


def _lines(text_: str) -> list[str]:
    return [line.strip() for line in text_.split("\n") if line.strip()]


def _append(note: str, line: str) -> str:
    if line in _lines(note):
        return note
    return f"{note}\n{line}" if note else line


def _set_note(conn, case_id: UUID, provision_id: int, note: str) -> None:
    conn.execute(text("UPDATE case_law SET note_ciphertext=:c WHERE case_id=:case AND provision_id=:provision"),
                 {"c": encrypt(note.encode(), _note_context(case_id, provision_id)) if note else None,
                  "case": case_id, "provision": provision_id})


def _laws(conn, case_id: UUID, provision_id: int | None = None):
    rows = conn.execute(text("""
        SELECT n.urn AS norm_urn,p.urn,p.article_ref,pv.heading_path,cl.source_version_id,cl.content_sha256,
            pv.source_status,LEFT(pv.text,320) AS excerpt,cl.created_at,pv.valid_from,pv.valid_to,
            cl.provision_id,cl.note_ciphertext,cur.id AS current_version_id,
            (cur.id IS NULL OR cur.content_sha256 <> cl.content_sha256) AS text_changed
        FROM case_law cl JOIN provision p ON p.id=cl.provision_id
        JOIN provision_version pv ON pv.id=cl.source_version_id
        JOIN norm n ON n.id=p.norm_id
        LEFT JOIN norm_snapshot ns ON ns.norm_id=p.norm_id AND ns.active
        LEFT JOIN provision_version cur ON cur.provision_id=p.id AND cur.snapshot_id=ns.id AND cur.valid_to IS NULL
        WHERE cl.case_id=:case AND (CAST(:provision AS bigint) IS NULL OR cl.provision_id=:provision)
        ORDER BY cl.created_at DESC
    """), {"case": case_id, "provision": provision_id}).mappings()
    return [_public(case_id, row) for row in rows]


def _public(case_id: UUID, row) -> dict:
    row = dict(row)
    norm = norm_of(row.pop("norm_urn"))
    row.update(norm=norm.key, norm_label=norm.label, unit=norm.unit)
    ciphertext, provision_id = row.pop("note_ciphertext"), row.pop("provision_id")
    row["note"] = decrypt(ciphertext, _note_context(case_id, provision_id)).decode() if ciphertext else ""
    return row


@router.get("")
def list_laws(case_id: UUID, context: RequestContext = Depends(current_context)) -> list[dict]:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        audit(conn, context, case_id, "law.list")
        return _laws(conn, case_id)


@router.post("")
def add_law(case_id: UUID, body: AddLaw, context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        found = conn.execute(text("""
            SELECT pv.provision_id,pv.content_sha256,pv.text,pv.valid_from FROM provision_version pv
            JOIN provision p ON p.id=pv.provision_id JOIN norm n ON n.id=p.norm_id
            WHERE pv.id=:id AND n.urn=ANY(:urns) AND pv.text<>''
        """), {"id": body.source_version_id, "urns": urns()}).one_or_none()
        if found is None:
            raise HTTPException(404, "Article version not found")
        lines = _lines(found.text)
        if body.fragment is not None and body.fragment >= len(lines):
            raise HTTPException(422, "Fragment not found in article")
        created = conn.execute(text("""
            INSERT INTO case_law(case_id,provision_id,source_version_id,content_sha256,added_by)
            VALUES(:case,:provision,:version,:hash,:user) ON CONFLICT (case_id,provision_id) DO NOTHING
        """), {"case": case_id, "provision": found.provision_id, "version": body.source_version_id,
               "hash": found.content_sha256, "user": context.user_id}).rowcount == 1
        audit(conn, context, case_id, "law.add")
        law = _laws(conn, case_id, found.provision_id)[0]
        if body.fragment is not None:
            # shortcut: no row lock, two simultaneous appends to one article can drop one; lock if that shows up.
            line = lines[body.fragment]
            if law["source_version_id"] != body.source_version_id and found.valid_from:
                # The case keeps the wording it already had, so the note says which one this line is from.
                line = f"[redação de {found.valid_from:%d/%m/%Y}] {line}"
            note = _append(law["note"], line)
            if note != law["note"]:
                if len(note) > 2000:
                    raise HTTPException(422, "Law note would exceed 2000 characters")
                _set_note(conn, case_id, found.provision_id, note)
                audit(conn, context, case_id, "law.note")
                law["note"] = note
        return {**law, "created": created}


@router.delete("/{source_version_id}", status_code=204)
def remove_law(case_id: UUID, source_version_id: int, context: RequestContext = Depends(current_context)) -> None:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        result = conn.execute(text("DELETE FROM case_law WHERE case_id=:case AND source_version_id=:version"),
                              {"case": case_id, "version": source_version_id})
        if not result.rowcount:
            raise HTTPException(404, "Law not found")
        audit(conn, context, case_id, "law.remove")


@router.patch("/{source_version_id}")
def note_law(case_id: UUID, source_version_id: int, body: LawNote, context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        provision_id = conn.execute(text("SELECT provision_id FROM case_law WHERE case_id=:case AND source_version_id=:version"),
                                    {"case": case_id, "version": source_version_id}).scalar()
        if provision_id is None:
            raise HTTPException(404, "Law not found")
        _set_note(conn, case_id, provision_id, body.note.strip())
        audit(conn, context, case_id, "law.note")
        return _laws(conn, case_id, provision_id)[0]
