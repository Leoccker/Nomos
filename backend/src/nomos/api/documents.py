"""Case-scoped upload, versions, processing status, reader and lexical search."""

from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import text

from nomos.documents.extract import MAX_BYTES
from nomos.security.auth import current_context
from nomos.security.context import RequestContext, audit, require_case, transaction
from nomos.security.crypto import blob_path, decrypt, write_blob
from nomos.security.delete import DOCUMENT_GONE, delete_document

router = APIRouter(prefix="/api/v1/cases/{case_id}/documents", tags=["documents"])
MEDIA = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
         ".txt": "text/plain"}


def _version(conn, document_id: UUID, case_id: UUID):
    row = conn.execute(text("SELECT id,current_version_id FROM document WHERE id=:id AND case_id=:case"),
                       {"id": document_id, "case": case_id}).one_or_none()
    if row is None:
        raise HTTPException(404, DOCUMENT_GONE)
    return row


async def _upload(request: Request, case_id: UUID, context: RequestContext,
                  document_id: UUID | None, filename: str | None) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
    name = Path(filename or "").name.strip()
    suffix = Path(name).suffix.lower()
    if not name or len(name) > 180 or suffix not in MEDIA:
        raise HTTPException(422, "Use a named PDF, DOCX or TXT file")
    if request.headers.get("content-type", "").split(";")[0] != MEDIA[suffix]:
        raise HTTPException(415, "Content-Type does not match filename")
    chunks = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BYTES:
            raise HTTPException(413, "File exceeds 20 MiB")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(422, "Empty file")
    if suffix == ".pdf" and not data.startswith(b"%PDF-"):
        raise HTTPException(422, "Invalid PDF")
    if suffix == ".docx" and not data.startswith(b"PK"):
        raise HTTPException(422, "Invalid DOCX")
    version_id = uuid4()
    created_document = document_id or uuid4()
    write_blob(str(case_id), str(version_id), data)
    try:
        with transaction(context=context, case_id=case_id) as conn:
            require_case(conn, case_id, "editor")
            if document_id:
                locked = conn.execute(text("SELECT id FROM document WHERE id=:id AND case_id=:case FOR UPDATE"),
                                      {"id": document_id, "case": case_id}).scalar_one_or_none()
                if locked is None:
                    raise HTTPException(404, DOCUMENT_GONE)
                number = conn.execute(text("SELECT COALESCE(MAX(version_no),0)+1 FROM document_version "
                                           "WHERE document_id=:id"), {"id": document_id}).scalar_one()
            else:
                conn.execute(text("INSERT INTO document(id,case_id,name,created_by) VALUES(:id,:case,:name,:user)"),
                             {"id": created_document, "case": case_id, "name": name, "user": context.user_id})
                number = 1
            conn.execute(text("""INSERT INTO document_version(id,case_id,document_id,version_no,original_name,
                media_type,blob_key,source_sha256,byte_size) VALUES(:id,:case,:doc,:number,:name,:type,:blob,:hash,:size)"""),
                {"id": version_id, "case": case_id, "doc": created_document, "number": number,
                 "name": name, "type": MEDIA[suffix], "blob": str(version_id),
                 "hash": sha256(data).hexdigest(), "size": size})
            conn.execute(text("""INSERT INTO ingestion_job(id,case_id,version_id,idempotency_key)
                VALUES(:id,:case,:version,:key)"""),
                {"id": uuid4(), "case": case_id, "version": version_id, "key": str(version_id)})
            audit(conn, context, case_id, "document.upload")
    except Exception:
        blob_path(str(case_id), str(version_id)).unlink(missing_ok=True)
        raise
    return {"document_id": created_document, "version_id": version_id,
            "version_no": number, "processing_status": "queued"}


@router.post("", status_code=202)
async def upload_document(case_id: UUID, request: Request, x_filename: str | None = Header(default=None),
                          context: RequestContext = Depends(current_context)) -> dict:
    return await _upload(request, case_id, context, None, x_filename)


@router.post("/{document_id}/versions", status_code=202)
async def upload_version(case_id: UUID, document_id: UUID, request: Request,
                         x_filename: str | None = Header(default=None),
                         context: RequestContext = Depends(current_context)) -> dict:
    return await _upload(request, case_id, context, document_id, x_filename)


@router.get("")
def list_documents(case_id: UUID, context: RequestContext = Depends(current_context)) -> list[dict]:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        # The screen polls this list while a document is processing: one event per user per 10 minutes.
        if not conn.execute(text("""SELECT EXISTS(SELECT 1 FROM audit_event WHERE case_id=:case AND actor_id=:user
            AND operation='document.list' AND created_at > now() - interval '10 minutes')"""),
            {"case": case_id, "user": context.user_id}).scalar_one():
            audit(conn, context, case_id, "document.list")
        rows = conn.execute(text("""SELECT d.id,d.name,d.current_version_id,d.created_at,
            v.processing_status,v.version_no,latest.processing_status AS latest_processing_status,
            latest.version_no AS latest_version_no FROM document d LEFT JOIN document_version v
            ON v.id=d.current_version_id LEFT JOIN LATERAL (
              SELECT processing_status,version_no FROM document_version
              WHERE document_id=d.id ORDER BY version_no DESC LIMIT 1) latest ON true
            WHERE d.case_id=:case ORDER BY d.created_at DESC"""),
            {"case": case_id})
        return [dict(row) for row in rows.mappings()]


@router.get("/search")
def search_documents(case_id: UUID, q: str, context: RequestContext = Depends(current_context)) -> list[dict]:
    if len(q.strip()) < 2 or len(q) > 200:
        raise HTTPException(422, "Search query must contain 2 to 200 characters")
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        audit(conn, context, case_id, "document.search")
        rows = conn.execute(text("""SELECT c.id AS chunk_id,c.version_id,c.page_no,
            LEFT(c.text,500) AS excerpt,c.content_sha256 FROM private_chunk c
            JOIN document d ON d.current_version_id=c.version_id
            WHERE c.case_id=:case AND to_tsvector('portuguese',c.text) @@ plainto_tsquery('portuguese',:q)
            ORDER BY ts_rank(to_tsvector('portuguese',c.text),plainto_tsquery('portuguese',:q)) DESC LIMIT 30"""),
            {"case": case_id, "q": q})
        return [dict(row) for row in rows.mappings()]


@router.get("/{document_id}")
def get_document(case_id: UUID, document_id: UUID,
                 context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        audit(conn, context, case_id, "document.metadata")
        _version(conn, document_id, case_id)
        document = conn.execute(text("SELECT id,name,current_version_id,created_at FROM document WHERE id=:id"),
                                {"id": document_id}).mappings().one()
        versions = conn.execute(text("""SELECT v.id,v.version_no,v.original_name,v.media_type,v.byte_size,
            v.processing_status,v.extraction_method,v.char_count,v.failure_code,v.created_at,v.processed_at,
            j.attempts FROM document_version v JOIN ingestion_job j ON j.version_id=v.id
            WHERE v.document_id=:id ORDER BY v.version_no DESC"""), {"id": document_id})
        return {**dict(document), "versions": [dict(row) for row in versions.mappings()]}


@router.delete("/{document_id}", status_code=204)
def remove_document(case_id: UUID, document_id: UUID, context: RequestContext = Depends(current_context)) -> None:
    delete_document(context, case_id, document_id)


@router.get("/{document_id}/versions/{version_id}/text")
def get_version_text(case_id: UUID, document_id: UUID, version_id: UUID,
                     context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        _version(conn, document_id, case_id)
        row = conn.execute(text("""SELECT processing_status,extraction_method,extracted_ciphertext,
            failure_code,version_no FROM document_version WHERE id=:id AND document_id=:doc"""),
            {"id": version_id, "doc": document_id}).one_or_none()
        if row is None:
            raise HTTPException(404, "Version not found")
        pages = conn.execute(text("""SELECT page_no,method,quality_score::double precision AS quality_score,
            char_count,warning FROM document_page
            WHERE version_id=:id ORDER BY page_no"""), {"id": version_id})
        content = decrypt(row.extracted_ciphertext, str(version_id).encode()).decode() if row.extracted_ciphertext else None
        audit(conn, context, case_id, "document.read")
        return {"version_id": version_id, "version_no": row.version_no,
                "processing_status": row.processing_status, "extraction_method": row.extraction_method,
                "failure_code": row.failure_code, "text": content,
                "pages": [dict(page) for page in pages.mappings()]}


@router.post("/{document_id}/versions/{version_id}/restore")
def restore_version(case_id: UUID, document_id: UUID, version_id: UUID,
                    context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        _version(conn, document_id, case_id)
        status = conn.execute(text("SELECT processing_status FROM document_version "
                                   "WHERE id=:id AND document_id=:doc"),
                              {"id": version_id, "doc": document_id}).scalar_one_or_none()
        if status not in ("ready", "partial"):
            raise HTTPException(409, "Version is not readable")
        conn.execute(text("UPDATE document SET current_version_id=:version WHERE id=:doc"),
                     {"version": version_id, "doc": document_id})
        audit(conn, context, case_id, "document.restore")
    return {"current_version_id": version_id}


@router.post("/{document_id}/versions/{version_id}/retry", status_code=202)
def retry_version(case_id: UUID, document_id: UUID, version_id: UUID,
                  context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        _version(conn, document_id, case_id)
        row = conn.execute(text("""SELECT v.processing_status,j.attempts FROM document_version v
            JOIN ingestion_job j ON j.version_id=v.id WHERE v.id=:id AND v.document_id=:doc FOR UPDATE OF j"""),
            {"id": version_id, "doc": document_id}).one_or_none()
        if row is None:
            raise HTTPException(404, "Version not found")
        if row.processing_status != "failed" or row.attempts >= 3:
            raise HTTPException(409, "Retry unavailable")
        conn.execute(text("UPDATE document_version SET processing_status='queued',failure_code=NULL WHERE id=:id"),
                     {"id": version_id})
        conn.execute(text("UPDATE ingestion_job SET status='queued',failure_code=NULL,updated_at=now() "
                          "WHERE version_id=:id"), {"id": version_id})
        audit(conn, context, case_id, "document.retry")
    return {"processing_status": "queued"}
