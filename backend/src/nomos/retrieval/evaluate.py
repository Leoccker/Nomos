"""Development recall/latency and separate abstention calibration; never touches final test."""

import argparse
import json
import os
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import UUID

from nomos.retrieval.hybrid import retrieve
from nomos.retrieval.answer import literal_options
from nomos.retrieval.query import coverage
from nomos.retrieval.ranking import RetrievalConfig, sufficiency
from nomos.security.context import RequestContext


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", type=UUID, required=True)
    parser.add_argument("--case-id", type=UUID, required=True)
    parser.add_argument("--compare-fusion", action="store_true")
    args = parser.parse_args()
    packaged = Path(os.environ.get("NOMOS_EVAL_DATASET", "/app/data/eval/retrieval_dev.json"))
    local = Path(__file__).resolve().parents[3] / "data/eval/retrieval_dev.json"
    dataset = json.loads((packaged if packaged.exists() else local).read_text())
    context = RequestContext(args.user_id, UUID(int=0))
    if args.compare_fusion:
        compare_fusion(dataset, context, args.case_id)
        return
    durations = []
    hits = 0
    for row in dataset["development"]:
        start = perf_counter()
        candidates, _ = retrieve(context, args.case_id, row["question"], scope="public", limit=8)
        durations.append((perf_counter() - start) * 1000)
        hit = any(item.norm == row["norm"] and item.article_ref == row["article_ref"]
                  for item in candidates)
        hits += hit
        print(f"dev {row['norm']} art.{row['article_ref']}: {'hit' if hit else 'miss'}")
    sorted_durations = sorted(durations)
    print(f"recall@8={hits}/{len(durations)} ({hits/len(durations):.3f}) "
          f"latency_ms_median={median(durations):.0f} "
          f"latency_ms_p95={sorted_durations[min(len(durations)-1, int(len(durations)*0.95))]:.0f}")
    rows = []
    for row in dataset["calibration"]:
        candidates, meta = retrieve(context, args.case_id, row["question"], scope="public", limit=8)
        rows.append((bool(row["supported"]), meta["coverage"] if candidates else 0.0))
    for threshold in (0.1, 0.25, 0.4, 0.6, 0.8):
        correct = sum((score >= threshold) == expected for expected, score in rows)
        print(f"calibration threshold={threshold:.2f} accuracy={correct}/{len(rows)}")
    print("These are development/calibration measurements only; no final-test quality claim.")


def compare_fusion(dataset: dict, context: RequestContext, case_id: UUID) -> None:
    dataset = {key: [dict(row, snippet=row.get("snippet") or row.get("evidence_anchor")) for row in rows]
               for key, rows in dataset.items() if key in {"development", "calibration"}}
    current = RetrievalConfig.from_env()
    configurations = {
        "baseline": replace(current, rrf_k=60, vector_weight=1, lexical_weight=1,
                            conjunctive=True, article_limit=30, semantic_thresholds={}, law_similarity={}),
        "default-runtime": current,
        "no-conjunctive": replace(current, rrf_k=60, vector_weight=1, lexical_weight=1,
                                  conjunctive=False, article_limit=30, semantic_thresholds={}, law_similarity={}),
        "weighted-60": replace(current, rrf_k=60, vector_weight=2, conjunctive=False,
                               article_limit=2, semantic_thresholds={}, law_similarity={}),
        "weighted-20": replace(current, rrf_k=20, vector_weight=2, conjunctive=False,
                               article_limit=2, semantic_thresholds={}, law_similarity={}),
        "weighted-10": replace(current, rrf_k=10, vector_weight=3, conjunctive=False,
                               article_limit=2, semantic_thresholds={}, law_similarity={}),
        "weighted-10-conjunctive": replace(current, rrf_k=10, vector_weight=3, conjunctive=True,
                                           article_limit=2, semantic_thresholds={}, law_similarity={}),
    }
    configurations = {name: config if name == "default-runtime" else replace(
        config, reranker_enabled=False, reranker_thresholds={}) for name, config in configurations.items()}
    for name, config in configurations.items():
        hits = reaches = passage_hits = passage_reaches = passage_count = 0
        groups: dict[str, dict[str, int]] = {}
        for row in dataset["development"]:
            found, meta = retrieve(context, case_id, row["question"], "public", config=config)
            matching = [item for item in found[:5] if item.norm == row["norm"]
                        and item.article_ref == row["article_ref"]
                        and (not row.get("snippet") or row["snippet"] in item.text)]
            hit = bool(matching)
            in_menu = any(any(not row.get("snippet") or row["snippet"] in quote
                              for quote in literal_options(item, limit=6)) for item in matching)
            passed = bool(found) and (coverage(row["question"], found) >= config.lexical_threshold
                                     if name == "baseline" else meta["sufficient"])
            if row.get("snippet") or row.get("evidence_anchor"):
                passage_count += 1
                passage_hits += hit
                passage_reaches += in_menu and passed
            hits += hit
            reaches += in_menu and passed
            group = groups.setdefault(row.get("vocabulary", "unlabelled"), {"questions": 0, "hits": 0, "reaches": 0})
            group["questions"] += 1
            group["hits"] += hit
            group["reaches"] += in_menu and passed
        print(json.dumps({"configuration": name, "settings": config.identity(),
                          "gate": "lexical-top3-v0" if name == "baseline" else (
                              "reranker-passage-v1" if config.reranker_enabled else "weighted-rrf-sufficiency-v2"),
                          "development_questions": len(dataset["development"]), "recall_at_5_hits": hits,
                          "evidence_reaches_generator": reaches, "metric_unit": "article_or_explicit_anchor",
                          "passage_questions": passage_count, "passage_hits": passage_hits if passage_count else None,
                          "passage_reaches": passage_reaches if passage_count else None, "vocabulary": groups}))
        calibration = []
        for row in dataset["calibration"]:
            found, meta = retrieve(context, case_id, row["question"], "public", config=config)
            calibration.append((row, found, meta))
        if not calibration:
            continue
        identity = calibration[0][2]
        if any((meta["embedding_model"], meta["embedding_revision"]) !=
               (identity["embedding_model"], identity["embedding_revision"]) for _, _, meta in calibration):
            raise RuntimeError("Embedding identity changed during calibration")
        thresholds = sorted({-1.0, 1.0} | {meta["semantic_similarity"] for _, _, meta in calibration
                                          if meta["semantic_similarity"] is not None})
        for threshold in [None] + ([] if name == "baseline" or config.reranker_enabled else thresholds):
            false_abstentions = false_passes = 0
            calibrated = replace(config, law_similarity={}, semantic_thresholds={} if threshold is None else {
                f"{identity['embedding_model']}@{identity['embedding_revision']}": {"public": threshold}})
            for row, found, meta in calibration:
                passed = sufficiency(row["question"], found, model=meta["embedding_model"],
                                     revision=meta["embedding_revision"], scope="public", config=calibrated)["sufficient"]
                if name == "baseline":
                    passed = bool(found) and coverage(row["question"], found) >= config.lexical_threshold
                false_abstentions += bool(row["supported"] and not passed)
                false_passes += bool(not row["supported"] and passed)
            print(json.dumps({"configuration": name, "calibration_questions": len(calibration),
                              "settings": calibrated.identity(), "embedding_model": identity["embedding_model"],
                              "embedding_revision": identity["embedding_revision"], "scope": "public",
                              "supported_questions": sum(bool(row["supported"]) for row, _, _ in calibration),
                              "unsupported_questions": sum(not row["supported"] for row, _, _ in calibration),
                              "semantic_threshold": threshold, "false_abstentions": false_abstentions,
                              "unsupported_questions_passing_gate": false_passes}))
    print("Development/calibration only. Gate passes are not validated generated answers. Final test untouched.")


if __name__ == "__main__":
    main()
