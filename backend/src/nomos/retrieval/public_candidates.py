"""Shared public-only SQL; caller owns authorization and transaction isolation."""
from dataclasses import dataclass, field
from datetime import date
from sqlalchemy import text
from sqlalchemy.engine import Connection
from nomos.ingestion.norms import article_label, norm_of, norms, transition_rule, urns
from nomos.retrieval.glossary import load_glossary, match_terms
from nomos.retrieval.models import Candidate
from nomos.retrieval.query import QUOTED_RE, _terms, article_reference, named_laws, sumula_mentions
from nomos.retrieval.ranking import RetrievalConfig

def _public_candidate(row) -> Candidate:
    if isinstance(row, Candidate):
        return row
    norm = norm_of(row.norm_urn)
    return Candidate(id=str(row.id), source_type="legislation", source_version_id=str(row.source_version_id),
                     content_sha256=row.content_sha256, text=row.text,
                     label=article_label(norm, row.article_ref),
                     urn=row.urn, norm=norm.key, article_ref=row.article_ref, source_url=row.source_url,
                     valid_from=row.valid_from, valid_to=row.valid_to, fonte_alteracao=row.fonte_alteracao)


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


_FIELDS = """SELECT pc.id,pc.text,pc.content_sha256,pv.id AS source_version_id,
        p.urn,p.article_ref,n.urn AS norm_urn,ns.source_url,pv.valid_from,pv.valid_to,pv.fonte_alteracao"""
FIRST_DAY = date(1988, 10, 5)  # the Constitution: no earlier date can be asked about
# Laws without history only have today's text, whatever the date; who reads it is told so.
IN_FORCE = """(CASE WHEN pv.valid_from IS NULL THEN pv.source_status='texto_consolidado'
        ELSE pv.legal_status='vigente' AND daterange(pv.valid_from,pv.valid_to) @> CAST(:as_of AS date) END)"""
_BASE = f"""FROM public_chunk pc JOIN retrieval_index ri ON ri.id=pc.index_id AND ri.active
        JOIN provision_version pv ON pv.id=pc.provision_version_id
        JOIN provision p ON p.id=pv.provision_id JOIN norm n ON n.id=p.norm_id
        JOIN norm_snapshot ns ON ns.id=pv.snapshot_id AND ns.active
        WHERE {IN_FORCE}"""


def transition_rules(conn, items: list[Candidate], as_of: date | None = None) -> list[Candidate]:
    """Rules that say how the cited articles apply on the date (today without one), unless they are already among the items."""
    present = {(item.norm, item.article_ref) for item in items}
    rules = {(norm.urn, ref) for item in items if (rule := transition_rule(item.norm, item.article_ref, as_of))
             for norm, ref in [rule] if (norm.key, ref) not in present}
    return [_public_candidate(row) for urn, ref in sorted(rules) for row in conn.execute(text(
        f"{_FIELDS} {_BASE} AND n.urn=:urn AND p.article_ref=:ref ORDER BY pc.chunk_no,pc.id"),
        {"urn": urn, "ref": ref, "as_of": as_of or date.today()}).mappings()]


def cancelled_sumulas(conn, question: str) -> list[Candidate]:
    """Súmulas no longer in force that the question names by number: the index leaves them out, so they are read here."""
    # "Súmula 603" may be the STJ's or the STF's, and "Súmula 9 do STF" may be the binding one.
    wanted = {(norms()[key].urn, number) for number, court in sumula_mentions(question)
              for key in {None: ("sv", "stj"), "stf": ("sv",)}.get(court, (court,)) if key in norms()}
    if not wanted:
        return []
    rows = conn.execute(text("""SELECT 'sumula-'||p.id AS id,pv.text,pv.content_sha256,pv.id AS source_version_id,
        p.urn,p.article_ref,n.urn AS norm_urn,ns.source_url,pv.valid_from,pv.valid_to,pv.fonte_alteracao
        FROM provision_version pv JOIN provision p ON p.id=pv.provision_id JOIN norm n ON n.id=p.norm_id
        JOIN norm_snapshot ns ON ns.id=pv.snapshot_id AND ns.active
        WHERE pv.source_status='revogado' AND n.urn=ANY(:urns) AND p.article_ref=ANY(:refs) ORDER BY p.id"""),
        {"urns": sorted({urn for urn, _ in wanted}), "refs": sorted({ref for _, ref in wanted})}).mappings().all()
    return [_public_candidate(row) for row in rows if (row.norm_urn, row.article_ref) in wanted]


def collect_public(conn: Connection, question: str, *, index_id: str,
                   vector: list[float], config: RetrievalConfig, as_of: date | None = None) -> PublicCandidates:
    index = index_id
    vector = '[' + ','.join(f'{value:.8g}' for value in vector) + ']'
    terms = sorted(_terms(question))
    lexical_query = ' OR '.join(terms) or question
    # Someone quoting a passage wants that passage, not every article that uses its words.
    phrases = QUOTED_RE.findall(question)
    conjunctive_query = ' '.join(f'"{phrase}"' for phrase in phrases) or ' '.join(terms) or question
    reference = article_reference(question)
    base = _BASE + " AND ri.id=:index AND n.urn=ANY(:urns)"
    fields = _FIELDS
    # A question that names its law is not answered by the others, which would crowd it out of the short lists.
    params = {"index": index, "urns": [norms()[key].urn for key in named_laws(question)] or urns(),
              "query": lexical_query, "conjunctive": conjunctive_query, "vector": vector,
              "as_of": as_of or date.today()}
    if reference is not None:
        ref, norm = reference
        norm_filter = " AND n.urn=:norm_urn" if norm else ""
        exact = conn.execute(text(fields + " " + base +
            " AND p.article_ref=:ref" + norm_filter + " ORDER BY pc.chunk_no,pc.id LIMIT 8"),
            {**params, "urns": urns(), "ref": ref, **({"norm_urn": norms()[norm].urn} if norm else {})}).mappings().all()
        
    else:
        exact = []
    precise = conn.execute(text(fields + " " + base + " AND to_tsvector('portuguese',pc.text) "
        "@@ websearch_to_tsquery('portuguese',:conjunctive) ORDER BY ts_rank_cd("
        "to_tsvector('portuguese',pc.text),websearch_to_tsquery('portuguese',:conjunctive)) DESC,pc.id LIMIT 30"),
        params).mappings().all() if config.conjunctive else []
    # ts_rank, not ts_rank_cd: with any-term matching, _cd puts an article repeating one word above one that has them all.
    lexical = conn.execute(text(fields + " " + base + " AND to_tsvector('portuguese',pc.text) "
        "@@ websearch_to_tsquery('portuguese',:query) ORDER BY ts_rank("
        "to_tsvector('portuguese',pc.text),websearch_to_tsquery('portuguese',:query)) DESC,pc.id LIMIT 30"),
        params).mappings().all()
    # Old wordings share the index: without this, the filter could leave fewer than 30 of the neighbours it returns.
    conn.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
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
                    {**params, "urns": urns(), "norm_urn": norms()[provision.norm].urn,
                     "ref": provision.article_ref, "anchor": provision.anchor}).mappings().all())
    return PublicCandidates([_public_candidate(row) for row in exact],
                            [_public_candidate(row) for row in precise],
                            [_public_candidate(row) for row in lexical], dense_items,
                            list({item.id: item for item in map(_public_candidate, glossary)}.values()))
