"""Measure SSE progress and validated local response with 1 and 5 clients.

Use a disposable confidential case with an indexed CF/ADCT corpus, owned by a user whose
plan allows two questions per sample today (admin set-plan). The token is
read only from NOMOS_BENCH_TOKEN and never printed.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from statistics import median
from time import perf_counter
from urllib.request import Request, urlopen
from uuid import UUID


def percentile(values, percent):
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, (len(ordered) * percent + 99) // 100 - 1))]


def one_request(base, case_id, token, question):
    request = Request(base + f"/api/v1/cases/{case_id}/chat/stream",
                      data=json.dumps({"question": question, "scope": "public"}).encode(),
                      headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                      method="POST")
    start = perf_counter()
    with urlopen(request, timeout=60) as response:
        first = None
        event = None
        result = None
        for line in response:
            decoded = line.decode().strip()
            if decoded.startswith("event: "):
                event = decoded[7:]
                if first is None:
                    first = (perf_counter() - start) * 1000
            elif decoded.startswith("data: "):
                payload = json.loads(decoded[6:])
                if event == "result":
                    result = payload
                elif event == "error":
                    raise RuntimeError(payload.get("detail", "SSE error"))
                elif event not in {"progress", None}:
                    raise RuntimeError(f"Unexpected unvalidated event: {event}")
    if result is None or result.get("confidential") is not True:
        raise RuntimeError("Use a confidential case and require a final result")
    return first, (perf_counter() - start) * 1000, result["status"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--case-id", type=UUID, required=True)
    parser.add_argument("--samples", type=int, default=15)
    args = parser.parse_args()
    token = os.environ.get("NOMOS_BENCH_TOKEN", "")
    if not token or args.samples < 5:
        raise SystemExit("Set NOMOS_BENCH_TOKEN and use at least five samples")
    questions = [
        "O que a Constituição diz sobre a dignidade da pessoa humana?",
        "Qual é a proteção constitucional ao meio ambiente?",
        "A saúde é direito de todos?",
        "Quais são os direitos sociais ligados à educação?",
        "O que o ADCT prevê sobre terras das comunidades quilombolas?",
    ]
    report = {}
    for concurrency in (1, 5):
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            future = [pool.submit(one_request, args.base, args.case_id, token,
                                  questions[i % len(questions)]) for i in range(args.samples)]
            rows = [item.result() for item in future]
        first = [row[0] for row in rows]
        total = [row[1] for row in rows]
        report[str(concurrency)] = {
            "samples": len(rows), "first_event_ms_p50": round(median(first)),
            "first_event_ms_p95": round(percentile(first, 95)),
            "local_response_ms_p50": round(median(total)),
            "local_response_ms_p95": round(percentile(total, 95)),
            "statuses": {value: sum(row[2] == value for row in rows)
                         for value in sorted({row[2] for row in rows})},
        }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
