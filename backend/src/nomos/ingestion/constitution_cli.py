"""Validate and publish the pinned Constitution and ADCT together."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

from sqlalchemy import create_engine

from nomos.ingestion.cli import publish_in_connection
from nomos.ingestion.constitution import ADCT_URN, CF_URN, Article, parse_constitution


def validate(raw: bytes, manifest: dict) -> dict[str, list[Article]]:
    digest = sha256(raw).hexdigest()
    if digest != manifest["source_sha256"]:
        raise ValueError(f"Snapshot SHA-256 differs from manifest: {digest}")
    decoded = raw.decode(manifest["encoding"])
    for marker in manifest["required_text"]:
        if marker not in decoded:
            raise ValueError(f"Snapshot lacks required marker: {marker}")
    parsed = parse_constitution(raw)
    for key, urn in (("cf", CF_URN), ("adct", ADCT_URN)):
        expected_norm = manifest["norms"][key]
        if expected_norm["norm_urn"] != urn:
            raise ValueError(f"Unexpected URN for {key}")
        articles = parsed[key]
        refs = [article.ref for article in articles]
        first, last = expected_norm["base_article_range"]
        expected = {str(number) for number in range(first, last + 1)}
        expected.update(expected_norm["suffixed_articles"])
        if len(refs) != len(set(refs)) or set(refs) != expected or len(refs) != expected_norm["expected_article_count"]:
            raise ValueError(f"{key} article manifest differs: missing={sorted(expected - set(refs))}, unexpected={sorted(set(refs) - expected)}")
        revoked = {article.ref for article in articles if article.source_status == "revogado"}
        if revoked != set(expected_norm["revoked_articles"]):
            raise ValueError(f"{key} revoked article manifest differs")
        if any(article.source_status not in {"texto_consolidado", "revogado"} for article in articles):
            raise ValueError(f"{key} contains an article without a current source status")
    return parsed


def publish(parsed: dict[str, list[Article]], manifest: dict) -> dict[str, str]:
    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.begin() as connection:
            return {
                key: publish_in_connection(connection, articles, {**manifest, **manifest["norms"][key]})
                for key, articles in parsed.items()
            }
    finally:
        engine.dispose()


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--manifest", type=Path, required=True)
    arguments.add_argument("--source", type=Path, required=True)
    args = arguments.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if args.source.name != manifest["source_file"]:
        raise ValueError("Snapshot filename differs from manifest")
    parsed = validate(args.source.read_bytes(), manifest)
    snapshots = publish(parsed, manifest)
    print(f"Published CF {snapshots['cf']} ({len(parsed['cf'])} articles) and ADCT {snapshots['adct']} ({len(parsed['adct'])} articles); SHA-256 {manifest['source_sha256']}")


if __name__ == "__main__":
    main()
