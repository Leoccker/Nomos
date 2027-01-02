"""Build the index of every published law and activate it in the caller's transaction."""

from hashlib import sha256
import os
import time
from uuid import NAMESPACE_URL, uuid4, uuid5

import httpx
from sqlalchemy import create_engine, text

from nomos.ingestion.norms import article_label, norm_of, urns
from nomos.retrieval.chunking import CHUNKER_VERSION, split_text
from nomos.retrieval.embedding_client import DIMENSION, Embeddings, embed
from nomos.retrieval.hybrid import _vector


def _embed_patiently(batch: list[str]) -> Embeddings:
    """A first import sends thousands of chunks: wait out the per-minute quota instead of discarding the work done."""
    for _ in range(5):
        try:
            return embed(batch)
        except httpx.HTTPStatusError as error:
            if error.response.status_code != 429:
                raise
            time.sleep(60)
    return embed(batch)


def embed_missing(texts: dict[str, str], known: dict[str, str], identity: tuple[str, str]) -> dict[str, str]:
    """Vector literal of every content hash; only texts without a known vector reach the embedding provider."""
    vectors = {digest: known[digest] for digest in texts if digest in known}
    missing = [digest for digest in texts if digest not in known]
    for start in range(0, len(missing), 100):  # the most texts Gemini takes in one call
        batch = missing[start:start + 100]
        encoded = _embed_patiently([texts[digest] for digest in batch])
        if (encoded.model, encoded.revision) != identity:
            raise ValueError("Embedding identity changed during indexing")
        vectors.update(zip(batch, map(_vector, encoded.vectors), strict=True))
    return vectors


def build_index(conn) -> str:
    rows = conn.execute(text("""SELECT pv.id AS version_id,pv.text,pv.heading_path,p.article_ref,
        n.urn,ns.source_sha256,ns.parser_version FROM provision_version pv
        JOIN provision p ON p.id=pv.provision_id JOIN norm n ON n.id=p.norm_id
        JOIN norm_snapshot ns ON ns.id=pv.snapshot_id AND ns.active
        WHERE n.urn=ANY(:urns) AND (pv.legal_status='vigente'
            OR pv.valid_from IS NULL AND pv.source_status='texto_consolidado')
        ORDER BY n.urn,p.id,pv.id"""), {"urns": urns()}).mappings().all()
    if missing := set(urns()) - {row.urn for row in rows}:
        raise ValueError(f"Import every law before indexing; missing: {', '.join(sorted(missing))}")
    # The index belongs to this exact set of texts: any new source or parser version makes another index.
    sources = sorted({(row.urn, row.source_sha256, row.parser_version) for row in rows})
    identity = sha256(repr(sources).encode()).hexdigest()
    chunks = []
    for row in rows:
        header = f"{article_label(norm_of(row.urn), row.article_ref)} — {row.heading_path}"
        for number, value in enumerate(split_text(row.text, header), 1):
            chunks.append((row.version_id, number, value))
    if not chunks:
        raise ValueError("No citable chunks produced")
    probe = _embed_patiently([chunks[0][2]])
    model = {"model": probe.model, "revision": probe.revision}
    active = conn.execute(text("""SELECT id FROM retrieval_index WHERE active AND source_sha256=:hash
        AND embedding_model=:model AND embedding_revision=:revision AND chunker_version=:chunker"""),
        {**model, "hash": identity, "chunker": CHUNKER_VERSION}).scalar_one_or_none()
    if active:
        return f"Index already active: {active} ({len(chunks)} chunks)"
    known = {row.content_sha256: row.embedding for row in conn.execute(text("""SELECT pc.content_sha256,
        pc.embedding::text AS embedding FROM public_chunk pc JOIN retrieval_index ri ON ri.id=pc.index_id
        WHERE ri.embedding_model=:model AND ri.embedding_revision=:revision"""), model)}
    texts = {sha256(value.encode()).hexdigest(): value for _, _, value in chunks}
    vectors = embed_missing(texts, known, (probe.model, probe.revision))
    # Older indexes go away: going back to an earlier text only embeds the chunks that differ.
    conn.execute(text("DELETE FROM public_chunk"))
    conn.execute(text("DELETE FROM retrieval_index"))
    index_id = uuid4()
    conn.execute(text("""INSERT INTO retrieval_index(id,source_sha256,embedding_model,embedding_revision,
        chunker_version,dimension,active) VALUES(:id,:hash,:model,:revision,:chunker,:dimension,true)"""),
        {**model, "id": index_id, "hash": identity, "chunker": CHUNKER_VERSION, "dimension": DIMENSION})
    for version_id, number, value in chunks:
        digest = sha256(value.encode()).hexdigest()
        conn.execute(text("""INSERT INTO public_chunk(id,index_id,provision_version_id,chunk_no,
            text,content_sha256,embedding) VALUES(:id,:index,:version,:number,:text,:hash,
            CAST(:vector AS vector))"""),
            {"id": uuid5(NAMESPACE_URL, f"{index_id}:{version_id}:{number}"),
             "index": index_id, "version": version_id, "number": number,
             "text": value, "hash": digest, "vector": vectors[digest]})
    return (f"Activated index {index_id}: {len(chunks)} chunks from {len(rows)} article wordings, "
            f"{len(texts.keys() - known.keys())} newly embedded")


def main() -> None:
    with create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True).begin() as conn:
        print(build_index(conn))


if __name__ == "__main__":
    main()
