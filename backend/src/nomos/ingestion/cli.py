"""Validate and publish the pinned CDC snapshot without fetching during import."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

from sqlalchemy import create_engine, text

from nomos.ingestion.cdc import NORM_URN, Article, parse_cdc


def validate(raw: bytes, manifest: dict) -> list[Article]:
    digest = sha256(raw).hexdigest()
    if digest != manifest["source_sha256"]:
        raise ValueError(f"Snapshot SHA-256 differs from manifest: {digest}")
    decoded = raw.decode(manifest["encoding"])
    for marker in manifest["required_text"]:
        if marker not in decoded:
            raise ValueError(f"Snapshot lacks required marker: {marker}")
    if manifest["norm_urn"] != NORM_URN:
        raise ValueError("Manifest norm URN differs from the parser")

    articles = parse_cdc(raw)
    actual = [article.ref for article in articles]
    first, last = manifest["base_article_range"]
    expected = {str(number) for number in range(first, last + 1)}
    expected.update(manifest["suffixed_articles"])
    if len(actual) != len(set(actual)):
        raise ValueError("Parser produced duplicate article identifiers")
    if set(actual) != expected or len(actual) != manifest["expected_article_count"]:
        raise ValueError(
            f"Article manifest differs: missing={sorted(expected - set(actual))}, "
            f"unexpected={sorted(set(actual) - expected)}"
        )
    return articles


def publish_in_connection(connection, articles: list[Article], manifest: dict) -> str:
    norm_id = connection.execute(
        text("""
            INSERT INTO norm (urn, name)
            VALUES (:urn, :name)
            ON CONFLICT (urn) DO UPDATE SET name = EXCLUDED.name
            RETURNING id
        """),
        {"urn": manifest["norm_urn"], "name": manifest["name"]},
    ).scalar_one()

    snapshot_id = connection.execute(
        text("""
            INSERT INTO norm_snapshot (norm_id, source_url, source_sha256, parser_version)
            VALUES (:norm_id, :source_url, :source_sha256, :parser_version)
            ON CONFLICT (norm_id, source_sha256, parser_version) DO UPDATE
            SET source_url = EXCLUDED.source_url
            RETURNING id
        """),
        {"norm_id": norm_id, **{key: manifest[key] for key in ("source_url", "source_sha256", "parser_version")}},
    ).scalar_one()

    for article in articles:
        provision_id = connection.execute(
            text("""
                INSERT INTO provision (norm_id, urn, article_ref, heading_path)
                VALUES (:norm_id, :urn, :article_ref, :heading_path)
                ON CONFLICT (urn) DO UPDATE SET heading_path = EXCLUDED.heading_path
                RETURNING id
            """),
            {"norm_id": norm_id, "urn": article.urn, "article_ref": article.ref,
             "heading_path": article.heading_path},
        ).scalar_one()
        connection.execute(
            text("""
                INSERT INTO provision_version
                    (provision_id, snapshot_id, heading_path, text, content_sha256, source_status)
                VALUES (:provision_id, :snapshot_id, :heading_path, :text, :content_sha256, :source_status)
                ON CONFLICT (provision_id, snapshot_id) DO NOTHING
            """),
            {"provision_id": provision_id, "snapshot_id": snapshot_id,
             "heading_path": article.heading_path, "text": article.text,
             "content_sha256": article.content_sha256,
             "source_status": getattr(article, "source_status", "texto_consolidado")},
        )
        stored = connection.execute(
            text("""
                SELECT content_sha256, heading_path, source_status
                FROM provision_version
                WHERE provision_id = :provision_id AND snapshot_id = :snapshot_id
            """),
            {"provision_id": provision_id, "snapshot_id": snapshot_id},
        ).one()
        if (stored.content_sha256 != article.content_sha256 or stored.heading_path != article.heading_path
            or stored.source_status != getattr(article, "source_status", "texto_consolidado")):
            raise ValueError("Existing snapshot differs; increment parser_version before reimport")

    connection.execute(
        text("UPDATE norm_snapshot SET active = false WHERE norm_id = :norm_id AND active"),
        {"norm_id": norm_id},
    )
    connection.execute(
        text("UPDATE norm_snapshot SET active = true WHERE id = :snapshot_id"),
        {"snapshot_id": snapshot_id},
    )
    return str(snapshot_id)


def publish(articles: list[Article], manifest: dict) -> str:
    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.begin() as connection:
            return publish_in_connection(connection, articles, manifest)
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
    articles = validate(args.source.read_bytes(), manifest)
    snapshot_id = publish(articles, manifest)
    print(f"Published CDC snapshot {snapshot_id}: {len(articles)} articles, SHA-256 {manifest['source_sha256']}")


if __name__ == "__main__":
    main()
