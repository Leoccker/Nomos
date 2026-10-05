"""Authorized CF/ADCT + current-case retrieval with lexical/dense RRF."""

from uuid import UUID, uuid4

from sqlalchemy import text

from nomos.ingestion.constitution import ADCT_URN, CF_URN
from nomos.retrieval.embedding_client import Embeddings, embed
from nomos.retrieval.models import Candidate
from nomos.retrieval.query import _terms, article_reference
from nomos.retrieval.ranking import RetrievalConfig, fuse, sufficiency
from nomos.retrieval.reranker import rerank
from nomos.security.context import RequestContext, require_case, transaction

def _vector(value: list[float]) -> str:
    return "[" + ",".join(f"{item:.8g}" for item in value) + "]"


def _public_candidate(row) -> Candidate:
    norm = "cf" if row.norm_urn == CF_URN else "adct"
    return Candidate(id=str(row.id), source_type="legislation", source_version_id=str(row.source_version_id),
                     content_sha256=row.content_sha256, text=row.text,
                     label=f"{'CF/1988' if norm == 'cf' else 'ADCT'}, Art. {row.article_ref}",
                     urn=row.urn, norm=norm, article_ref=row.article_ref, source_url=row.source_url)


def _private_candidate(row) -> Candidate:
    return Candidate(id=str(row.id), source_type="case_document", source_version_id=str(row.version_id),
                     content_sha256=row.content_sha256, text=row.text,
                     label=f"{row.name}, p. {row.page_no}", document_id=str(row.document_id),
                     document_version_id=str(row.version_id), page_no=row.page_no)


def _ensure_private_vectors(context: RequestContext, case_id: UUID, identity: Embeddings) -> None:
    # Authorization and current-version filtering happen before any text reaches the local adapter.
    while True:
        with transaction(context=context, case_id=case_id) as conn:
            require_case(conn, case_id)
            missing = conn.execute(text("""SELECT pc.id,pc.text FROM private_chunk pc
                JOIN document d ON d.current_version_id=pc.version_id AND d.case_id=pc.case_id
                JOIN document_version dv ON dv.id=pc.version_id AND dv.processing_status IN ('ready','partial')
                WHERE pc.case_id=:case AND NOT EXISTS (
                  SELECT 1 FROM private_vector v WHERE v.chunk_id=pc.id
                    AND v.embedding_model=:model AND v.embedding_revision=:revision)
                ORDER BY d.created_at DESC,pc.page_no,pc.chunk_no LIMIT 128"""),
                {"case": case_id, "model": identity.model, "revision": identity.revision}).mappings().all()
        if not missing:
            return
        for start in range(0, len(missing), 16):
            batch = missing[start:start + 16]
            encoded = embed([row.text for row in batch])
            if (encoded.model, encoded.revision) != (identity.model, identity.revision):
                raise ValueError("Embedding model changed during private indexing")
            with transaction(context=context, case_id=case_id) as conn:
                require_case(conn, case_id)
                for row, vector in zip(batch, encoded.vectors, strict=True):
                    conn.execute(text("""INSERT INTO private_vector(id,case_id,chunk_id,embedding_model,
                        embedding_revision,embedding)
                        SELECT :id,pc.case_id,pc.id,:model,:revision,CAST(:vector AS vector)
                        FROM private_chunk pc JOIN document d ON d.current_version_id=pc.version_id
                        JOIN document_version dv ON dv.id=pc.version_id AND dv.processing_status IN ('ready','partial')
                        WHERE pc.id=:chunk AND pc.case_id=:case ON CONFLICT DO NOTHING"""),
                        {"id": uuid4(), "model": identity.model, "revision": identity.revision,
                         "vector": _vector(vector), "chunk": row.id, "case": case_id})


def retrieve(context: RequestContext, case_id: UUID, question: str,
             scope: str = "all", limit: int = 8, *,
             config: RetrievalConfig | None = None) -> tuple[list[Candidate], dict]:
    if scope not in {"all", "public", "case"}:
        raise ValueError("Unknown retrieval scope")
    config = config or RetrievalConfig.from_env()
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
    encoded = embed([question], kind="query")
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        index = conn.execute(text("""SELECT id FROM retrieval_index WHERE active
            AND embedding_model=:model AND embedding_revision=:revision"""),
            {"model": encoded.model, "revision": encoded.revision}).scalar_one_or_none()
    if index is None and scope != "case":
        raise RuntimeError("Public semantic index is missing or uses another embedding model")
    if scope != "public":
        _ensure_private_vectors(context, case_id, encoded)
    vector = _vector(encoded.vectors[0])
    terms = sorted(_terms(question))
    lexical_query = " OR ".join(terms) or question
    conjunctive_query = " ".join(terms) or question
    lexical_candidates = []
    dense_candidates = []
    exact_candidates = []
    precise_candidates = []
    counts = {"legislation": 0, "case_document": 0}
    reference = article_reference(question) if scope != "case" else None
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        if scope != "case":
            base = """FROM public_chunk pc JOIN retrieval_index ri ON ri.id=pc.index_id AND ri.active
                JOIN provision_version pv ON pv.id=pc.provision_version_id
                JOIN provision p ON p.id=pv.provision_id JOIN norm n ON n.id=p.norm_id
                JOIN norm_snapshot ns ON ns.id=pv.snapshot_id AND ns.active
                WHERE ri.id=:index AND pv.source_status='texto_consolidado'
                  AND n.urn IN (:cf,:adct)"""
            fields = """SELECT pc.id,pc.text,pc.content_sha256,pv.id AS source_version_id,
                p.urn,p.article_ref,n.urn AS norm_urn,ns.source_url"""
            params = {"index": index, "cf": CF_URN, "adct": ADCT_URN,
                      "query": lexical_query, "conjunctive": conjunctive_query, "vector": vector}
            if reference is not None:
                ref, norm = reference
                norm_filter = " AND n.urn=:norm_urn" if norm else ""
                exact = conn.execute(text(fields + " " + base +
                    " AND p.article_ref=:ref" + norm_filter + " ORDER BY pc.chunk_no,pc.id LIMIT 8"),
                    {**params, "ref": ref, **({"norm_urn": CF_URN if norm == "cf" else ADCT_URN}
                                             if norm else {})}).mappings().all()
                exact_candidates.extend(_public_candidate(row) for row in exact)
            else:
                exact = []
            precise = conn.execute(text(fields + " " + base + " AND to_tsvector('portuguese',pc.text) "
                "@@ websearch_to_tsquery('portuguese',:conjunctive) ORDER BY ts_rank_cd("
                "to_tsvector('portuguese',pc.text),websearch_to_tsquery('portuguese',:conjunctive)) DESC,pc.id LIMIT 30"),
                params).mappings().all() if config.conjunctive else []
            lexical = conn.execute(text(fields + " " + base + " AND to_tsvector('portuguese',pc.text) "
                "@@ websearch_to_tsquery('portuguese',:query) ORDER BY ts_rank_cd(" 
                "to_tsvector('portuguese',pc.text),websearch_to_tsquery('portuguese',:query)) DESC,pc.id LIMIT 30"),
                params).mappings().all()
            dense = conn.execute(text(fields + ",1 - (pc.embedding <=> CAST(:vector AS vector)) AS similarity " + base +
                " ORDER BY pc.embedding <=> CAST(:vector AS vector),pc.id LIMIT 30"), params).mappings().all()
            lexical_candidates.extend(_public_candidate(row) for row in lexical)
            precise_candidates.extend(_public_candidate(row) for row in precise)
            for row in dense:
                candidate = _public_candidate(row)
                candidate.similarity = float(row.similarity)
                dense_candidates.append(candidate)
            counts["legislation"] = len({str(row.id) for row in exact + precise + lexical + dense})
        if scope != "public":
            base = """FROM private_chunk pc JOIN document d ON d.current_version_id=pc.version_id
                JOIN document_version dv ON dv.id=pc.version_id AND dv.processing_status IN ('ready','partial')
                WHERE pc.case_id=:case"""
            fields = """SELECT pc.id,pc.text,pc.content_sha256,pc.version_id,pc.page_no,
                d.id AS document_id,d.name"""
            params = {"case": case_id, "query": lexical_query, "conjunctive": conjunctive_query, "vector": vector,
                      "model": encoded.model, "revision": encoded.revision}
            precise = conn.execute(text(fields + " " + base + " AND to_tsvector('portuguese',pc.text) "
                "@@ websearch_to_tsquery('portuguese',:conjunctive) ORDER BY ts_rank_cd("
                "to_tsvector('portuguese',pc.text),websearch_to_tsquery('portuguese',:conjunctive)) DESC,pc.id LIMIT 30"),
                params).mappings().all() if config.conjunctive else []
            lexical = conn.execute(text(fields + " " + base + " AND to_tsvector('portuguese',pc.text) "
                "@@ websearch_to_tsquery('portuguese',:query) ORDER BY ts_rank_cd(" 
                "to_tsvector('portuguese',pc.text),websearch_to_tsquery('portuguese',:query)) DESC,pc.id LIMIT 30"),
                params).mappings().all()
            dense_base = base.replace("FROM private_chunk pc", "FROM private_chunk pc JOIN private_vector v ON v.chunk_id=pc.id")
            dense = conn.execute(text(fields + ",1 - (v.embedding <=> CAST(:vector AS vector)) AS similarity " + dense_base +
                " AND v.embedding_model=:model AND v.embedding_revision=:revision "
                "ORDER BY v.embedding <=> CAST(:vector AS vector),pc.id LIMIT 30"), params).mappings().all()
            lexical_candidates.extend(_private_candidate(row) for row in lexical)
            precise_candidates.extend(_private_candidate(row) for row in precise)
            for row in dense:
                candidate = _private_candidate(row)
                candidate.similarity = float(row.similarity)
                dense_candidates.append(candidate)
            counts["case_document"] = len({str(row.id) for row in precise + lexical + dense})
    results = fuse(lexical_candidates, dense_candidates, exact=exact_candidates, precise=precise_candidates,
                   config=config, reference=reference)
    if config.reranker_enabled:
        results = rerank(question, results)
    results = results[:limit]
    return results, {"counts": counts, "embedding_model": encoded.model,
                     "embedding_revision": encoded.revision, "configuration": config.identity(),
                     **sufficiency(question, results, model=encoded.model, revision=encoded.revision,
                                   scope=scope, config=config)}
