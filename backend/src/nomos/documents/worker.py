"""Separate bounded document processor. A lease and case context gate every write."""

import argparse
from hashlib import sha256
import os
import time
from uuid import uuid4

from sqlalchemy import create_engine, text

from nomos.documents.extract import extract
from nomos.retrieval.chunking import split_text
from nomos.security.crypto import encrypt, read_blob


def _context(conn, job: dict) -> None:
    for key, value in (("nomos.case_id", job["case_id"]), ("nomos.job_id", job["job_id"]),
                       ("nomos.lease_token", job["lease_token"])):
        conn.execute(text("SELECT set_config(:key,:value,true)"), {"key": key, "value": str(value)})


def process_one(engine) -> bool:
    with engine.begin() as conn:
        job = conn.execute(text("SELECT * FROM claim_next_document_job()")).mappings().one_or_none()
        if job is None:
            return False
        job = dict(job)
    try:
        with engine.begin() as conn:
            _context(conn, job)
            row = conn.execute(text("SELECT media_type,blob_key FROM document_version WHERE id=:id"),
                               {"id": job["version_id"]}).one()
            conn.execute(text("UPDATE document_version SET processing_status='processing' WHERE id=:id"),
                         {"id": job["version_id"]})
        data = read_blob(str(job["case_id"]), str(job["version_id"]))
        result = extract(data, row.media_type)
        failure = result.failure_code
    except Exception as error:
        result = None
        failure = str(error) if isinstance(error, ValueError) and str(error) in {
            "file_size_invalid", "invalid_docx", "invalid_pdf", "too_many_pages", "page_too_large",
            "ocr_failed", "too_much_text", "unsupported_media_type", "docx_too_large"} else "extraction_failed"
    with engine.begin() as conn:
        _context(conn, job)
        # RLS returns no row if the lease expired or deletion blocked the case.
        # The lock makes a document deletion wait for this publication, or this one find no document.
        current = conn.execute(text("""SELECT j.id FROM ingestion_job j JOIN document_version v ON v.id=j.version_id
            JOIN document d ON d.id=v.document_id WHERE j.id=:id AND j.lease_token=:lease FOR UPDATE OF d"""),
                               {"id": job["job_id"], "lease": job["lease_token"]}).scalar_one_or_none()
        if current is None:
            return True
        if result is not None:
            for page in result.pages:
                conn.execute(text("""INSERT INTO document_page(version_id,case_id,page_no,method,quality_score,char_count,warning)
                    VALUES(:version,:case,:page,:method,:quality,:chars,:warning)
                    ON CONFLICT (version_id,page_no) DO UPDATE SET method=EXCLUDED.method,
                    quality_score=EXCLUDED.quality_score,char_count=EXCLUDED.char_count,warning=EXCLUDED.warning"""),
                    {"version": job["version_id"], "case": job["case_id"], "page": page.number,
                     "method": page.method, "quality": page.quality, "chars": len(page.text), "warning": page.warning})
                if page.warning is None:
                    for chunk_no, chunk_text in enumerate(split_text(page.text), 1):
                        conn.execute(text("""INSERT INTO private_chunk(id,case_id,version_id,page_no,chunk_no,text,content_sha256)
                            VALUES(:id,:case,:version,:page,:chunk,:text,:hash)"""),
                            {"id": uuid4(), "case": job["case_id"], "version": job["version_id"],
                             "page": page.number, "chunk": chunk_no, "text": chunk_text,
                             "hash": sha256(chunk_text.encode()).hexdigest()})
            full_text = "\n\n".join(page.text for page in result.pages)
            status = result.status
            method = result.method
        else:
            full_text = ""
            status = "failed"
            method = "none"
        conn.execute(text("""UPDATE document_version SET processing_status=:status,
            extraction_method=:method,extracted_ciphertext=:cipher,char_count=:chars,
            failure_code=:failure,processed_at=now() WHERE id=:id"""),
            {"status": status, "method": method,
             "cipher": encrypt(full_text.encode(), str(job["version_id"]).encode()) if full_text else None,
             "chars": len(full_text), "failure": failure, "id": job["version_id"]})
        if status in ("ready", "partial"):
            conn.execute(text("""UPDATE document SET current_version_id=:version WHERE id=(
                SELECT document_id FROM document_version WHERE id=:version)"""),
                {"version": job["version_id"]})
        conn.execute(text("""UPDATE ingestion_job SET status=:status,failure_code=:failure,
            lease_token=NULL,lease_until=NULL,updated_at=now() WHERE id=:id"""),
            {"status": "failed" if status == "failed" else "done", "failure": failure, "id": job["job_id"]})
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    engine = create_engine(os.environ["WORKER_DATABASE_URL"], pool_pre_ping=True)
    while True:
        processed = process_one(engine)
        if args.once:
            break
        if not processed:
            time.sleep(2)


if __name__ == "__main__":
    main()
