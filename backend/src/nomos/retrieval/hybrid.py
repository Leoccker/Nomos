"""Authorized public law + current-case retrieval with lexical/dense RRF."""

from dataclasses import replace
from datetime import date
from uuid import UUID, uuid4
from time import perf_counter
from nomos.retrieval.public_candidates import collect_public, _public_candidate
from nomos.retrieval.trace import RetrievalTrace
from nomos.retrieval.answer import literal_options

from sqlalchemy import text

from nomos.retrieval.embedding_client import Embeddings, embed
from nomos.retrieval.glossary import expand_for_scoring, load_glossary
from nomos.retrieval.models import Candidate
from nomos.retrieval.query import _terms, article_reference, contains_expression, quoted_expressions
from nomos.retrieval.ranking import RetrievalConfig, fuse, sufficiency
from nomos.retrieval.reranker import rerank, score_options
from nomos.security.context import RequestContext, require_case, transaction

def _vector(value: list[float]) -> str:
    return "[" + ",".join(f"{item:.8g}" for item in value) + "]"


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
             config: RetrievalConfig | None = None, trace: RetrievalTrace | None = None,
             as_of: date | None = None) -> tuple[list[Candidate], dict]:
    if scope not in {"all", "public", "case"}:
        raise ValueError("Unknown retrieval scope")
    config = config or RetrievalConfig.from_env()
    if config.reranker_enabled and scope not in config.reranker_scopes:
        # Scopes not selected for the reranker policy keep the default gate.
        config = replace(config, reranker_enabled=False)
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
    started = perf_counter()
    encoded = embed([question], kind="query")
    if trace is not None:
        trace.timings["embedding"] = perf_counter() - started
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
    glossary_candidates = []
    counts = {"legislation": 0, "case_document": 0}
    reference = article_reference(question) if scope != "case" else None
    started = perf_counter()
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        if scope != "case":
            public = collect_public(conn, question, index_id=str(index), vector=encoded.vectors[0], config=config,
                                    as_of=as_of)
            exact_candidates.extend(public.exact)
            precise_candidates.extend(public.conjunctive)
            lexical_candidates.extend(public.lexical)
            dense_candidates.extend(public.dense)
            glossary_candidates.extend(public.glossary)
            counts['legislation'] = len(public.union())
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
    if trace is not None:
        trace.timings['sql'] = perf_counter() - started
        trace.record('initial', exact_candidates + precise_candidates + lexical_candidates + dense_candidates
                     + glossary_candidates)
        trace.record('glossary', glossary_candidates)
    started = perf_counter()
    results = fuse(lexical_candidates, dense_candidates, exact=exact_candidates, precise=precise_candidates,
                   glossary=glossary_candidates, config=config, reference=reference)
    if trace is not None:
        trace.timings['fusion'] = perf_counter() - started
        trace.record('fusion', results)
        trace.record('reranker_input', results[:config.reranker_candidate_limit])
    started = perf_counter()
    if config.reranker_enabled:
        pinned = {item.id for item in glossary_candidates} if config.glossary_pin else set()
        if config.quote_rule:
            expressions = quoted_expressions(question)
            pinned |= {item.id for item in results if contains_expression(item.citable_text(), expressions)}
        scoring_query = expand_for_scoring(question, load_glossary()) if config.glossary_meaning else None
        if config.reranker_reorders:
            results = rerank(question, results, limit=config.reranker_candidate_limit, pinned=pinned,
                             scoring_query=scoring_query)
        else:
            # Fusion keeps its order; only the evidence the gate reads is scored.
            head = sorted(results[:config.reranker_candidate_limit], key=lambda item: item.id not in pinned)
            results = score_options(question, head[:5], scoring_query=scoring_query) + head[5:]
    if trace is not None:
        trace.timings['reranking'] = perf_counter() - started
        trace.record('reranker_output', results)
        trace.record('top5', results[:5])
        started = perf_counter()
        trace.record_menu(results[:5], {item.id: literal_options(item, limit=6) for item in results[:5]})
        trace.timings['menu'] = perf_counter() - started
    results = results[:limit]
    started = perf_counter()
    decision = sufficiency(question, results, model=encoded.model, revision=encoded.revision, scope=scope, config=config)
    if "approved_quotes" in decision:
        # Generation and citation resolution may only use quotes the passage gate approved.
        for item in results[:5]:
            item.approved_quote_indices = tuple(decision["approved_quotes"].get(item.id, ()))
    if trace is not None:
        trace.timings['sufficiency'] = perf_counter() - started
        trace.decision = decision
    return results, {"counts": counts, "embedding_model": encoded.model,
                     "embedding_revision": encoded.revision, "configuration": config.identity(),
                     "retrieval_policy": policy_name(config), **decision}


def policy_name(config: RetrievalConfig) -> str:
    if not config.reranker_enabled:
        return "lexical-semantic"
    if not config.passage_gate:
        return "reranker-candidate"
    return "passage-gate-" + ("reranked" if config.reranker_reorders else "fusion-order")
