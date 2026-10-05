"""Shared public-only SQL; caller owns authorization and transaction isolation."""
from dataclasses import dataclass, field
from sqlalchemy import text
from sqlalchemy.engine import Connection
from nomos.ingestion.constitution import CF_URN, ADCT_URN
from nomos.retrieval.glossary import load_glossary, match_terms
from nomos.retrieval.models import Candidate
from nomos.retrieval.query import _terms, article_reference
from nomos.retrieval.ranking import RetrievalConfig

def _public_candidate(row) -> Candidate:
    if isinstance(row, Candidate):
        return row
    norm = "cf" if row.norm_urn == CF_URN else "adct"
    return Candidate(id=str(row.id), source_type="legislation", source_version_id=str(row.source_version_id),
                     content_sha256=row.content_sha256, text=row.text,
                     label=f"{'CF/1988' if norm == 'cf' else 'ADCT'}, Art. {row.article_ref}",
                     urn=row.urn, norm=norm, article_ref=row.article_ref, source_url=row.source_url)


@dataclass
class PublicCandidates:
    exact: list[Candidate]
    conjunctive: list[Candidate]
    lexical: list[Candidate]
    dense: list[Candidate]
    glossary: list[Candidate] = field(default_factory=list)

    def union(self) -> list[Candidate]:
        return list({item.id: item for values in (self.exact, self.conjunctive, self.lexical, self.dense, self.glossary)
                     for item in values}.values())


def collect_public(conn: Connection, question: str, *, index_id: str,
                   vector: list[float], config: RetrievalConfig) -> PublicCandidates:
    index = index_id
    vector = '[' + ','.join(f'{value:.8g}' for value in vector) + ']'
    terms = sorted(_terms(question))
    lexical_query = ' OR '.join(terms) or question
    conjunctive_query = ' '.join(terms) or question
    reference = article_reference(question)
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
    dense_items = [_public_candidate(row) for row in dense]
    for item, row in zip(dense_items, dense):
        item.similarity = float(row.similarity)
    glossary = []
    if config.glossary_enabled:
        for entry in match_terms(question, load_glossary()):
            for provision in entry.provisions:
                glossary.extend(conn.execute(text(fields + " " + base +
                    " AND n.urn=:norm_urn AND p.article_ref=:ref AND strpos(pc.text,:anchor)>0"
                    " ORDER BY pc.chunk_no,pc.id LIMIT 2"),
                    {**params, "norm_urn": CF_URN if provision.norm == "cf" else ADCT_URN,
                     "ref": provision.article_ref, "anchor": provision.anchor}).mappings().all())
    return PublicCandidates([_public_candidate(row) for row in exact],
                            [_public_candidate(row) for row in precise],
                            [_public_candidate(row) for row in lexical], dense_items,
                            list({item.id: item for item in map(_public_candidate, glossary)}.values()))
