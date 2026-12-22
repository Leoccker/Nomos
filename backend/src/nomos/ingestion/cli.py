"""Validate and publish every pinned law without fetching during import."""

import json
import os
from pathlib import Path

from sqlalchemy import create_engine, text

from nomos.ingestion.norms import manifest_paths
from nomos.ingestion.parser import Article, validate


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
             "source_status": article.source_status},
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
            or stored.source_status != article.source_status):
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


def publish_page(connection, path: Path) -> str:
    """Publish every norm of a manifest's page."""
    manifest = json.loads(path.read_text(encoding="utf-8"))
    parsed = validate((path.parents[1] / "raw" / manifest["source_file"]).read_bytes(), manifest)
    for key, articles in parsed.items():
        publish_in_connection(connection, articles, {**manifest, **manifest["norms"][key]})
    counts = ", ".join(f"{key.upper()} ({len(articles)} articles)" for key, articles in parsed.items())
    return f"Published {counts}; SHA-256 {manifest['source_sha256']}"


def main() -> None:
    with create_engine(os.environ["DATABASE_URL"]).begin() as connection:
        for path in manifest_paths():
            print(publish_page(connection, path))


if __name__ == "__main__":
    main()
