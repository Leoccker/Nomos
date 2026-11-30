"""Freeze a human-reviewed CF/ADCT evaluation set without exposing its final holdout.

The final JSON must live outside this repository. Set NOMOS_EVAL_LOCK_KEY to a
base64-encoded 32-byte key and keep that key outside the repository too.
"""

import argparse
import base64
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import unicodedata

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/src"))
from nomos.retrieval.eval_dataset import validate_groups
from nomos.ingestion.constitution import parse_constitution  # noqa: E402


def normalized(value):
    text = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(ch for ch in text if not unicodedata.combining(ch))))


def read_reviewed(path, source_hash, parsed, allowed_splits):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("source_sha256") != source_hash:
        raise ValueError(f"{path}: source snapshot differs")
    rows = data.get("examples")
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{path}: examples are missing")
    for row in rows:
        if row.get("split") not in allowed_splits or row.get("review_status") != "approved":
            raise ValueError(f"{row.get('id')}: wrong split or missing human approval")
        if not row.get("reviewed_by") or not row.get("reviewed_at"):
            raise ValueError(f"{row.get('id')}: reviewer identity and date are required")
        question = row.get("question", "").strip()
        if len(question) < 12 or len(question) > 1000:
            raise ValueError(f"{row.get('id')}: invalid question length")
        if row.get("supported") is True:
            norm, ref, anchor = row.get("norm"), row.get("article_ref"), row.get("evidence_anchor")
            if norm not in parsed or not ref or not anchor:
                raise ValueError(f"{row.get('id')}: expected source is incomplete")
            article = next((item for item in parsed[norm] if item.ref == ref), None)
            if article is None or article.source_status != "texto_consolidado" or anchor not in article.text:
                raise ValueError(f"{row.get('id')}: evidence anchor does not match the pinned current text")
        elif row.get("supported") is False:
            if any(row.get(field) for field in ("norm", "article_ref", "evidence_anchor")):
                raise ValueError(f"{row.get('id')}: negative example has a gold source")
        else:
            raise ValueError(f"{row.get('id')}: supported must be true or false")
        for ref in (row.get("alternative_refs") or []) + (row.get("partial_refs") or []):
            article = next((item for item in parsed.get(ref.get("norm"), []) if item.ref == ref.get("article_ref")), None)
            if article is None or article.source_status != "texto_consolidado":
                raise ValueError(f"{row.get('id')}: alternative or partial source is not current text")
    return rows


def freeze(reviewed, final, output, key):
    final = final.resolve()
    if final.is_relative_to(ROOT.resolve()):
        raise ValueError("Final-test input must stay outside the repository")
    manifest = json.loads((ROOT / "backend/data/manifests/constitution.json").read_text())
    source_hash = manifest["source_sha256"]
    raw = (ROOT / "backend/data/raw" / manifest["source_file"]).read_bytes()
    if sha256(raw).hexdigest() != source_hash:
        raise ValueError("Pinned Constitution snapshot differs from manifest")
    parsed = parse_constitution(raw)
    for norm in ("cf", "adct"):
        if len(parsed[norm]) != manifest["norms"][norm]["expected_article_count"]:
            raise ValueError(f"Unexpected {norm} article count")
    dev_cal = read_reviewed(reviewed, source_hash, parsed, {"development", "calibration"})
    final_rows = read_reviewed(final, source_hash, parsed, {"final_test"})
    rows = dev_cal + final_rows
    counts = Counter(row["split"] for row in rows)
    if min(counts.get(split, 0) for split in ("development", "calibration", "final_test")) < 10:
        raise ValueError("At least 10 reviewed examples per partition are required for this MVP set")
    ids = [row["id"] for row in rows]
    questions = [normalized(row["question"]) for row in rows]
    if len(set(ids)) != len(ids) or len(set(questions)) != len(questions):
        raise ValueError("Duplicate id or question across partitions")
    validate_groups(rows)
    # Keep all examples about a provision in one partition to avoid easy leakage.
    source_splits = {}
    for row in rows:
        if row["supported"]:
            key_ref = (row["norm"], row["article_ref"])
            prior = source_splits.setdefault(key_ref, row["split"])
            if prior != row["split"]:
                raise ValueError(f"Source {key_ref} crosses partitions")
    if len(key) != 32:
        raise ValueError("NOMOS_EVAL_LOCK_KEY must contain 32 bytes")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output directory must be new or empty; frozen sets are immutable")
    output.mkdir(parents=True, exist_ok=True)
    artifacts = {}
    for split in ("development", "calibration"):
        payload = json.dumps([row for row in rows if row["split"] == split],
                             ensure_ascii=False, sort_keys=True, indent=2).encode() + b"\n"
        name = split + ".json"
        (output / name).write_bytes(payload)
        artifacts[name] = sha256(payload).hexdigest()
    final_payload = json.dumps(final_rows, ensure_ascii=False, sort_keys=True).encode()
    nonce = os.urandom(12)
    sealed = b"NOMOS-EVAL-1" + nonce + AESGCM(key).encrypt(nonce, final_payload, source_hash.encode())
    (output / "final_test.enc").write_bytes(sealed)
    artifacts["final_test.enc"] = sha256(sealed).hexdigest()
    lock = {"created_at": datetime.now(timezone.utc).isoformat(),
            "source_sha256": source_hash, "counts": dict(counts), "artifacts_sha256": artifacts,
            "rule": "Development selects models; calibration sets thresholds; final_test.enc is opened only after choices are frozen."}
    (output / "manifest.json").write_text(json.dumps(lock, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    return lock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewed", type=Path, default=ROOT / "backend/data/eval/review_queue.json")
    parser.add_argument("--final", type=Path, required=True, help="human-reviewed JSON outside the repository")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    encoded = os.environ.get("NOMOS_EVAL_LOCK_KEY", "")
    try:
        key = base64.b64decode(encoded, validate=True)
    except ValueError as error:
        raise SystemExit("NOMOS_EVAL_LOCK_KEY must be base64") from error
    result = freeze(args.reviewed, args.final, args.output, key)
    print(json.dumps({"output": str(args.output), "counts": result["counts"],
                      "source_sha256": result["source_sha256"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
