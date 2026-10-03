"""Read-only CF/ADCT experiment; draft legal negatives, no final dataset or hosted inference."""

from dataclasses import replace
import hashlib
import json
from pathlib import Path
import time
import sys

from sqlalchemy import text

from comparar_embeddings import BASE, FIELDS, CASES, lexical, fuse
from nomos.db import get_engine
from nomos.ingestion.constitution import CF_URN, ADCT_URN
from nomos.retrieval.answer import literal_options
from nomos.retrieval.embedding_client import embed
from nomos.retrieval.hybrid import _vector
from nomos.retrieval.ranking import RetrievalConfig, sufficiency
from nomos.retrieval.reranker import rerank
from nomos.retrieval.reranker_evaluate import choose_threshold


LEGAL_NEGATIVES = [
    "Qual o prazo de contestação previsto no Código de Processo Civil?",
    "Quais os requisitos da usucapião extraordinária segundo o Código Civil?",
    "Qual a pena mínima e máxima do furto simples no Código Penal?",
    "Como a CLT calcula o aviso prévio proporcional por ano de serviço?",
    "Qual o prazo decadencial para impetrar mandado de segurança segundo a Lei 12.016?",
    "Qual o prazo prescricional para repetição de indébito segundo o Código Tributário Nacional?",
]


def main():
    dataset_path = Path(__file__).resolve().parents[1] / "backend/data/eval/retrieval_dev.json"
    dataset_bytes = dataset_path.read_bytes()
    dataset = json.loads(dataset_bytes)
    base_config = RetrievalConfig()
    records = []
    reranker_identity = None
    with get_engine().begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        encoded = embed(["identidade"], kind="query")
        index = conn.execute(text("SELECT id FROM retrieval_index WHERE active AND embedding_model=:model "
                                  "AND embedding_revision=:revision"),
                             {"model": encoded.model, "revision": encoded.revision}).scalar_one()
        params = {"index": index, "cf": CF_URN, "adct": ADCT_URN}
        def retrieve(question):
            nonlocal reranker_identity
            exact, precise, disjunctive = lexical(conn, params, question)
            query_embedding = embed([question], kind="query")
            if (query_embedding.model, query_embedding.revision) != (encoded.model, encoded.revision):
                raise RuntimeError("Embedding identity changed during evaluation")
            vector = _vector(query_embedding.vectors[0])
            dense = conn.execute(text(FIELDS + ",1-(pc.embedding <=> CAST(:vector AS vector)) AS similarity "
                                       + BASE + " ORDER BY pc.embedding <=> CAST(:vector AS vector),pc.id LIMIT 30"),
                                 {**params, "vector": vector}).mappings().all()
            baseline = fuse([precise, disjunctive, dense], exact, config=base_config, question=question)
            started = time.perf_counter()
            ranked = rerank(question, baseline)
            identities = {(item.rerank_model, item.rerank_revision) for item in ranked if item.rerank_score is not None}
            if len(identities) > 1:
                raise RuntimeError("Reranker identity changed during evaluation")
            if identities:
                identity = identities.pop()
                if reranker_identity is not None and identity != reranker_identity:
                    raise RuntimeError("Reranker identity changed during evaluation")
                reranker_identity = identity
            records.append({"question": question, "seconds": time.perf_counter() - started,
                            "candidates": [{"id": item.id, "label": item.label, "score": item.rerank_score,
                                            "model": item.rerank_model, "revision": item.rerank_revision}
                                           for item in ranked]})
            print(f"Measured query {len(records)}", file=sys.stderr, flush=True)
            return baseline, ranked
        calibration = []
        for row in dataset["calibration"] + [{"question": question, "supported": False} for question in LEGAL_NEGATIVES]:
            baseline, ranked = retrieve(row["question"])
            calibration.append((row, baseline, ranked))
        identities = {(item.rerank_model, item.rerank_revision) for _, _, ranked in calibration
                      for item in ranked if item.rerank_score is not None}
        if len(identities) != 1:
            raise RuntimeError("Reranker identity changed during calibration")
        model, revision = identities.pop()
        threshold = choose_threshold([(row["supported"], sufficiency(
            row["question"], ranked, model=encoded.model, revision=encoded.revision, scope="public",
            config=replace(base_config, reranker_enabled=True))["reranker_score"])
            for row, _, ranked in calibration])
        experiment = replace(base_config, reranker_enabled=True,
                             reranker_thresholds={f"{model}@{revision}": {"public": threshold}})
        def gate(question, items, config):
            return sufficiency(question, items, model=encoded.model, revision=encoded.revision,
                               scope="public", config=config)["sufficient"]
        calibration_summary = {}
        for name, config, position in (("current", base_config, 1), ("reranker", experiment, 2)):
            false_passes = false_abstentions = 0
            for record in calibration:
                row = record[0]
                passed = gate(row["question"], record[position], config)
                false_passes += not row["supported"] and passed
                false_abstentions += row["supported"] and not passed
            calibration_summary[name] = {"false_passes": false_passes, "false_abstentions": false_abstentions}
        results = {}
        for split, cases in (("development", [(row["question"], row["norm"], row["article_ref"], row.get("snippet", ""))
                                               for row in dataset["development"]]), ("exploratory_18", CASES)):
            rows = []
            for question, norm, article, snippet in cases:
                baseline, ranked = retrieve(question)
                def result(items, config):
                    matching = [item for item in items[:5] if item.norm == norm and item.article_ref == article]
                    in_menu = any(any(snippet in quote for quote in literal_options(item, limit=6)) for item in matching)
                    return {"top5_menu": in_menu, "reaches": in_menu and gate(question, items, config)}
                rows.append({"question": question, "current": result(baseline, base_config),
                             "reranker": result(ranked, experiment)})
            results[split] = {name: {key: sum(row[name][key] for row in rows) for key in ("top5_menu", "reaches")}
                              for name in ("current", "reranker")}
            results[split]["rows"] = rows
    print(json.dumps({"status": "exploratory; legal negatives require human review; final untouched",
                      "index": str(index), "embedding": f"{encoded.model}@{encoded.revision}",
                      "dataset_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
                      "calibration_questions": len(calibration), "calibration": calibration_summary,
                      "settings": experiment.identity(), "results": results, "records": records}, ensure_ascii=False))


if __name__ == "__main__":
    main()
