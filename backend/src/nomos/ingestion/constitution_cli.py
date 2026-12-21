"""Validate and publish the pinned Constitution and ADCT together."""

import argparse
import json
import os
from pathlib import Path

from sqlalchemy import create_engine

from nomos.ingestion.cli import publish_in_connection
from nomos.ingestion.constitution import Article, validate


def publish(connection, parsed: dict[str, list[Article]], manifest: dict) -> dict[str, str]:
    return {key: publish_in_connection(connection, articles, {**manifest, **manifest["norms"][key]})
            for key, articles in parsed.items()}


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--manifest", type=Path, required=True)
    args = arguments.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    parsed = validate((args.manifest.parents[1] / "raw" / manifest["source_file"]).read_bytes(), manifest)
    with create_engine(os.environ["DATABASE_URL"]).begin() as connection:
        snapshots = publish(connection, parsed, manifest)
    print(f"Published CF {snapshots['cf']} ({len(parsed['cf'])} articles) and ADCT {snapshots['adct']} ({len(parsed['adct'])} articles); SHA-256 {manifest['source_sha256']}")


if __name__ == "__main__":
    main()
