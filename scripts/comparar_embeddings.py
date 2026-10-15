"""Compare local E5 and Gemini embeddings on legal-language questions over CF/ADCT.

Exploratory diagnostic, not the locked evaluation: 18 questions written for this
comparison, each with the provision expected to answer it. Only the public corpus
is embedded by the hosted model. Gemini vectors are cached outside the database in
scripts/.cache/; FTS lists and RRF repeat nomos.retrieval.hybrid.retrieve.

Since 2026-10-15 the runtime embed() is gemini-embedding-2 (ADR-002), so the column labelled
"E5" reports the runtime model; the E5 numbers recorded in the ADR predate that change.

Run inside the api image so it reaches the database and the local embedding service:
  docker compose run --rm --no-deps -T -v "$PWD/scripts:/work" api python /work/comparar_embeddings.py
"""

import argparse
import json
import math
import os
from pathlib import Path
import time

import httpx
from sqlalchemy import text

from nomos.db import get_engine
from nomos.ingestion.constitution import ADCT_URN, CF_URN
from nomos.retrieval.answer import literal_options
from nomos.retrieval.embedding_client import embed
from nomos.retrieval.hybrid import _public_candidate, _vector
from nomos.retrieval.public_candidates import collect_public
from nomos.retrieval.models import Candidate
from nomos.retrieval.ranking import RetrievalConfig, fuse as fuse_candidates, sufficiency
from nomos.retrieval.reranker import rerank
from nomos.retrieval.query import _terms, article_reference, coverage

# (question, norm, article_ref, text that identifies the expected provision)
CASES = [
    ("Cabe prisão civil do depositário infiel?", "cf", "5", "depositário infiel"),
    ("Quais os requisitos para impetração de mandado de segurança?", "cf", "5", "mandado de segurança"),
    ("A lei penal pode retroagir em prejuízo do réu?", "cf", "5", "lei penal não retroagirá"),
    ("Há direito adquirido oponível a emenda constitucional?", "cf", "5", "direito adquirido"),
    ("Quais são as cláusulas pétreas da Constituição?", "cf", "60", "objeto de deliberação"),
    ("Qual o quórum de aprovação de emenda constitucional?", "cf", "60", "três quintos"),
    ("É admitida a acumulação remunerada de cargos públicos de professor?", "cf", "37", "acumulação remunerada"),
    ("O servidor estável pode perder o cargo por insuficiência de desempenho?", "cf", "41", "avaliação periódica de desempenho"),
    ("Qual o alcance da inelegibilidade reflexa do cônjuge do chefe do Executivo?", "cf", "14", "jurisdição do titular"),
    ("Hipóteses de perda da nacionalidade do brasileiro", "cf", "12", "perda da nacionalidade"),
    ("Compete ao STF julgar originariamente o Presidente da República por crime comum?", "cf", "102", "infrações penais comuns"),
    ("Cabe ADI perante o STF contra lei municipal?", "cf", "102", "ação direta de inconstitucionalidade"),
    ("Competência privativa da União para legislar sobre direito processual", "cf", "22", "processual"),
    ("A imunidade tributária recíproca alcança o patrimônio dos entes federados?", "cf", "150", "uns dos outros"),
    ("Em que consiste o princípio da anterioridade nonagesimal?", "cf", "150", "noventa dias"),
    ("Vedação de utilização de tributo com efeito de confisco", "cf", "150", "efeito de confisco"),
    ("A empregada gestante tem estabilidade provisória?", "adct", "10", "empregada gestante"),
    ("Qual o prazo da licença-paternidade enquanto não regulamentada?", "adct", "10", "licença-paternidade"),
]

BASE = """FROM public_chunk pc JOIN retrieval_index ri ON ri.id=pc.index_id AND ri.active
    JOIN provision_version pv ON pv.id=pc.provision_version_id
    JOIN provision p ON p.id=pv.provision_id JOIN norm n ON n.id=p.norm_id
    JOIN norm_snapshot ns ON ns.id=pv.snapshot_id AND ns.active
    WHERE ri.id=:index AND pv.source_status='texto_consolidado' AND n.urn IN (:cf,:adct)"""
FIELDS = """SELECT pc.id,pc.text,pc.content_sha256,pv.id AS source_version_id,
    p.urn,p.article_ref,n.urn AS norm_urn,ns.source_url"""
FTS = (" {base} AND to_tsvector('portuguese',pc.text) @@ websearch_to_tsquery('portuguese',:{q}) "
       "ORDER BY ts_rank_cd(to_tsvector('portuguese',pc.text),websearch_to_tsquery('portuguese',:{q})) DESC,pc.id LIMIT 30")
CACHE_DIR = Path(__file__).resolve().parent / ".cache"


def hit(item, norm, ref, snippet):
    return item.norm == norm and item.article_ref == ref and snippet in item.text


def rank_of(items, norm, ref, snippet):
    return next((i for i, item in enumerate(items, 1) if hit(item, norm, ref, snippet)), None)


def fuse(lists, exact=(), *, config=None, question=""):
    precise, lexical_rows, dense_rows = lists
    dense = []
    for row in dense_rows:
        candidate = _public_candidate(row)
        candidate.similarity = row.similarity if isinstance(row, Candidate) else row.get("similarity")
        dense.append(candidate)
    result = fuse_candidates([_public_candidate(row) for row in lexical_rows], dense,
                           exact=[_public_candidate(row) for row in exact],
                           precise=[_public_candidate(row) for row in precise],
                           config=config, reference=article_reference(question))
    return rerank(question, result, limit=config.reranker_candidate_limit) if config and config.reranker_enabled else result


def lexical(conn, params, question):
    """Exact-article, conjunctive and disjunctive lists, as in hybrid.retrieve."""
    terms = sorted(_terms(question))
    params = {**params, "query": " OR ".join(terms) or question, "conjunctive": " ".join(terms) or question}
    exact = []
    reference = article_reference(question)
    if reference:
        ref, norm = reference
        extra = {"ref": ref, **({"norm_urn": CF_URN if norm == "cf" else ADCT_URN} if norm else {})}
        exact = conn.execute(text(FIELDS + " " + BASE + " AND p.article_ref=:ref" +
                                  (" AND n.urn=:norm_urn" if norm else "") + " ORDER BY pc.chunk_no,pc.id LIMIT 8"),
                             {**params, **extra}).mappings().all()
    conj = conn.execute(text(FIELDS + FTS.format(base=BASE, q="conjunctive")), params).mappings().all()
    disj = conn.execute(text(FIELDS + FTS.format(base=BASE, q="query")), params).mappings().all()
    return exact, conj, disj


def normalize(vector):
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


class Gemini:
    def __init__(self, model, dimensions):
        self.model, self.dimensions = model, dimensions
        self.key = os.environ["GEMINI_API_KEY"].strip()
        self.url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"

    def embed(self, texts, task):
        body = {"requests": [{"model": f"models/{self.model}", "content": {"parts": [{"text": value}]},
                              "taskType": task, "outputDimensionality": self.dimensions} for value in texts]}
        for attempt in range(8):
            response = httpx.post(self.url, headers={"x-goog-api-key": self.key}, json=body, timeout=120)
            if response.status_code == 429 or response.status_code >= 500:
                wait = 15 * (attempt + 1)
                print(f"  HTTP {response.status_code}; aguardando {wait}s", flush=True)
                time.sleep(wait)
                continue
            response.raise_for_status()
            vectors = [item["values"] for item in response.json()["embeddings"]]
            if len(vectors) != len(texts) or any(len(vector) != self.dimensions for vector in vectors):
                raise ValueError("Unexpected Gemini embedding response")
            return [normalize(vector) for vector in vectors]
        raise RuntimeError("Gemini embeddings: too many retries")


def index_corpus(gemini, chunks):
    cache_file = CACHE_DIR / f"{gemini.model}-{gemini.dimensions}.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    missing = [row for row in chunks if str(row.id) not in cache]
    print(f"{len(chunks)} trechos; {len(missing)} sem vetor {gemini.model} no cache", flush=True)
    started = time.perf_counter()
    for start in range(0, len(missing), 100):
        batch = missing[start:start + 100]
        for row, vector in zip(batch, gemini.embed([row.text for row in batch], "RETRIEVAL_DOCUMENT")):
            cache[str(row.id)] = vector
        CACHE_DIR.mkdir(exist_ok=True)
        cache_file.write_text(json.dumps(cache))
        print(f"  {start + len(batch)}/{len(missing)}", flush=True)
    if missing:
        print(f"Indexação Gemini: {time.perf_counter() - started:.1f}s")
    return {key: cache[key] for key in (str(row.id) for row in chunks)}


def outcome(fused, question, norm, ref, snippet, *, model="", revision="", config=None, baseline=False):
    target = next((item for item in fused[:5] if hit(item, norm, ref, snippet)), None)
    in_menu = bool(target) and any(snippet in quote for quote in literal_options(target, limit=6))
    gate = sufficiency(question, fused[:8], model=model, revision=revision, scope="public",
                       config=config or RetrievalConfig.from_env())
    if baseline:
        gate["coverage"] = coverage(question, fused[:8])
        gate["sufficient"] = gate["coverage"] >= 0.60
    return {"rrf": rank_of(fused, norm, ref, snippet), "coverage": gate["coverage"],
            "top5": in_menu, "reaches": in_menu and gate["sufficient"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default="gemini-embedding-001")
    parser.add_argument("--dimensions", type=int, default=768)
    parser.add_argument("--local-only", action="store_true", help="Skip Gemini calls and use only the local E5")
    args = parser.parse_args()
    gemini = None if args.local_only else Gemini(args.model, args.dimensions)
    config = RetrievalConfig.from_env()
    baseline_config = RetrievalConfig(rrf_k=60, vector_weight=1, conjunctive=True, article_limit=30)

    with get_engine().begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"), {})
        e5 = embed(["identidade"], kind="query")
        index = conn.execute(text("""SELECT id FROM retrieval_index WHERE active
            AND embedding_model=:model AND embedding_revision=:revision"""),
            {"model": e5.model, "revision": e5.revision}).scalar_one()
        params = {"index": index, "cf": CF_URN, "adct": ADCT_URN}
        chunks = conn.execute(text(FIELDS + " " + BASE + " ORDER BY pc.id"), params).mappings().all()
        by_id = {str(row.id): row for row in chunks}
        hosted = index_corpus(gemini, chunks) if gemini else {}
        query_vectors = gemini.embed([case[0] for case in CASES], "RETRIEVAL_QUERY") if gemini else [None] * len(CASES)

        rows = []
        for (question, norm, ref, snippet), query_vector in zip(CASES, query_vectors):
            encoded = embed([question], kind="query")
            if (encoded.model, encoded.revision) != (e5.model, e5.revision):
                raise RuntimeError('Embedding identity changed during evaluation')
            collected = collect_public(conn, question, index_id=str(index), vector=encoded.vectors[0], config=baseline_config)
            exact, conj, disj, e5_dense = collected.exact, collected.conjunctive, collected.lexical, collected.dense
            closest = sorted(hosted, key=lambda key: (-sum(a * b for a, b in zip(query_vector, hosted[key])), key))[:30] if gemini else []
            gemini_dense = [by_id[key] for key in closest]
            rank = lambda rows_: rank_of([_public_candidate(row) for row in rows_], norm, ref, snippet)
            rows.append({"question": question, "target": f"{norm.upper()} {ref}",
                         "e5_dense": rank(e5_dense), "gemini_dense": rank(gemini_dense),
                         "e5_baseline": outcome(fuse([conj, disj, e5_dense], exact, config=baseline_config, question=question),
                                                question, norm, ref, snippet, baseline=True),
                         "e5": outcome(fuse([conj, disj, e5_dense], exact, config=config, question=question),
                                       question, norm, ref, snippet, model=e5.model, revision=e5.revision, config=config),
                         "gemini": outcome(fuse([conj, disj, gemini_dense], exact, config=config, question=question),
                                           question, norm, ref, snippet, config=config),
                         "gemini_top3": [_public_candidate(row).label for row in gemini_dense[:3]]})

    show = lambda value: "—" if value is None else str(value)
    mark = lambda value: "✅" if value else "❌"
    print(f"\nModelo local: {e5.model}@{e5.revision}\n")
    if gemini:
        print(f"Modelo hospedado: {gemini.model} ({gemini.dimensions} dimensões)")
    print("Configuração: " + json.dumps(config.identity(), sort_keys=True))
    if not gemini:
        print("| # | Pergunta | Vetorial | RRF antes | RRF depois | Cobertura depois | Chega antes | Chega depois |")
        print("|---|---|---|---|---|---|---|---|")
        for number, row in enumerate(rows, 1):
            print(f"| {number} | {row['question']} | {show(row['e5_dense'])} | {show(row['e5_baseline']['rrf'])} | "
                  f"{show(row['e5']['rrf'])} | {row['e5']['coverage']:.2f} | {mark(row['e5_baseline']['reaches'])} | "
                  f"{mark(row['e5']['reaches'])} |")
        count = lambda model, key: sum(1 for row in rows if row[model][key])
        print(f"E5 antes/depois: top 5 e menu {count('e5_baseline', 'top5')}/{count('e5', 'top5')}; "
              f"chega ao gerador {count('e5_baseline', 'reaches')}/{count('e5', 'reaches')}")
        print("Verificação rápida, não conjunto de avaliação; nenhuma chamada ao Gemini.")
        return
    if gemini:
        print("Gemini sem portão semântico calibrado: esta comparação aplica apenas o sinal lexical a ele.")
    print("| # | Pergunta | Alvo | vet. E5 | vet. Gemini | RRF E5 | RRF Gemini | cobertura | chega E5 | chega Gemini |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for number, row in enumerate(rows, 1):
        print(f"| {number} | {row['question']} | {row['target']} | {show(row['e5_dense'])} | {show(row['gemini_dense'])} | "
              f"{show(row['e5']['rrf'])} | {show(row['gemini']['rrf'])} | {row['e5']['coverage']:.2f} / "
              f"{row['gemini']['coverage']:.2f} | {mark(row['e5']['reaches'])} | {mark(row['gemini']['reaches'])} |")
    print()
    for number, row in enumerate(rows, 1):
        print(f"{number}. vetorial Gemini, 3 primeiros: {row['gemini_top3']}")
    within = lambda key, limit: sum(1 for row in rows if row[key] is not None and row[key] <= limit)
    count = lambda model, key: sum(1 for row in rows if row[model][key])
    print(f"\nE5 antes/depois: top 5 e menu {count('e5_baseline', 'top5')}/{count('e5', 'top5')}; "
          f"chega ao gerador {count('e5_baseline', 'reaches')}/{count('e5', 'reaches')}")
    print(f"\nResumo ({len(rows)} perguntas)         E5   Gemini")
    print(f"  vetorial em 1º lugar          {within('e5_dense', 1):>3}  {within('gemini_dense', 1):>6}")
    print(f"  vetorial no top 5             {within('e5_dense', 5):>3}  {within('gemini_dense', 5):>6}")
    print(f"  RRF no top 5 e trecho no menu {count('e5', 'top5'):>3}  {count('gemini', 'top5'):>6}")
    print(f"  chega ao modelo (gate atual) {count('e5', 'reaches'):>3}  {count('gemini', 'reaches'):>6}")


if __name__ == "__main__":
    main()
