"""Development recall/latency and separate abstention calibration; never touches final test."""

import argparse
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import UUID

from nomos.retrieval.hybrid import retrieve
from nomos.security.context import RequestContext


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", type=UUID, required=True)
    parser.add_argument("--case-id", type=UUID, required=True)
    args = parser.parse_args()
    packaged = Path(os.environ.get("NOMOS_EVAL_DATASET", "/app/data/eval/retrieval_dev.json"))
    local = Path(__file__).resolve().parents[3] / "data/eval/retrieval_dev.json"
    dataset = json.loads((packaged if packaged.exists() else local).read_text())
    context = RequestContext(args.user_id, UUID(int=0))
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


if __name__ == "__main__":
    main()
