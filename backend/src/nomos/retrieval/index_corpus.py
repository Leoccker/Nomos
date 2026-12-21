"""Build the CF/ADCT index and activate it in the caller's transaction."""

from hashlib import sha256
import os
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import create_engine, text

from nomos.ingestion.constitution import ADCT_URN, CF_URN
from nomos.retrieval.chunking import CHUNKER_VERSION, split_text
from nomos.retrieval.embedding_client import DIMENSION, embed
from nomos.retrieval.hybrid import _vector


def build_index(conn) -> str:
    rows = conn.execute(text("""SELECT pv.id AS version_id,pv.text,pv.heading_path,p.article_ref,
        n.urn,ns.source_sha256 FROM provision_version pv
        JOIN provision p ON p.id=pv.provision_id JOIN norm n ON n.id=p.norm_id
        JOIN norm_snapshot ns ON ns.id=pv.snapshot_id AND ns.active
        WHERE n.urn IN (:cf,:adct) AND pv.source_status='texto_consolidado'
        ORDER BY n.urn,p.id"""), {"cf": CF_URN, "adct": ADCT_URN}).mappings().all()
    if not rows or {row.urn for row in rows} != {CF_URN, ADCT_URN}:
        raise ValueError("Both CF and ADCT must be imported before indexing")
    hashes = {row.source_sha256 for row in rows}
    if len(hashes) != 1:
        raise ValueError("CF/ADCT snapshots differ")
    chunks = []
    for row in rows:
        norm = "CF/1988" if row.urn == CF_URN else "ADCT"
        header = f"{norm}, Art. {row.article_ref} — {row.heading_path}"
        for number, value in enumerate(split_text(row.text, header), 1):
            chunks.append((row.version_id, number, value))
    if not chunks:
        raise ValueError("No citable chunks produced")
    first = embed([value for _, _, value in chunks[:16]])
    existing = conn.execute(text("""SELECT id,active FROM retrieval_index
        WHERE source_sha256=:hash AND embedding_model=:model AND embedding_revision=:revision
          AND chunker_version=:chunker"""),
        {"hash": next(iter(hashes)), "model": first.model, "revision": first.revision,
         "chunker": CHUNKER_VERSION}).one_or_none()
    if existing and existing.active:
        current = conn.execute(text("""SELECT count(*) FROM public_chunk pc
            JOIN provision_version pv ON pv.id=pc.provision_version_id
            JOIN norm_snapshot ns ON ns.id=pv.snapshot_id AND ns.active
            WHERE pc.index_id=:id"""), {"id": existing.id}).scalar_one()
        if current == len(chunks):
            return f"Index already active: {existing.id} ({len(chunks)} chunks expected)"
    index_id = existing.id if existing else uuid4()
    if existing:
        conn.execute(text("DELETE FROM public_chunk WHERE index_id=:id"), {"id": index_id})
    else:
        conn.execute(text("""INSERT INTO retrieval_index(id,source_sha256,embedding_model,
            embedding_revision,chunker_version,dimension) VALUES(:id,:hash,:model,:revision,:chunker,:dimension)"""),
            {"id": index_id, "hash": next(iter(hashes)), "model": first.model,
            "revision": first.revision, "chunker": CHUNKER_VERSION, "dimension": DIMENSION})
    for start in range(0, len(chunks), 16):
        batch = chunks[start:start + 16]
        encoded = first if start == 0 else embed([value for _, _, value in batch])
        if (encoded.model, encoded.revision) != (first.model, first.revision):
            raise ValueError("Embedding identity changed during indexing")
        for (version_id, number, value), vector in zip(batch, encoded.vectors, strict=True):
            conn.execute(text("""INSERT INTO public_chunk(id,index_id,provision_version_id,chunk_no,
                text,content_sha256,embedding) VALUES(:id,:index,:version,:number,:text,:hash,
                CAST(:vector AS vector))"""),
                {"id": uuid5(NAMESPACE_URL, f"{index_id}:{version_id}:{number}"),
                 "index": index_id, "version": version_id, "number": number,
                 "text": value, "hash": sha256(value.encode()).hexdigest(), "vector": _vector(vector)})
    count = conn.execute(text("SELECT count(*) FROM public_chunk WHERE index_id=:id"),
                         {"id": index_id}).scalar_one()
    if count != len(chunks):
        raise ValueError("Index incomplete")
    conn.execute(text("UPDATE retrieval_index SET active=false WHERE active"))
    conn.execute(text("UPDATE retrieval_index SET active=true WHERE id=:id"), {"id": index_id})
    return f"Activated index {index_id}: {count} chunks from {len(rows)} current CF/ADCT articles"


def main() -> None:
    with create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True).begin() as conn:
        print(build_index(conn))


if __name__ == "__main__":
    main()
