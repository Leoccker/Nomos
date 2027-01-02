"""Validate and publish every pinned law without fetching during import."""

from hashlib import sha256
import json
import os
from pathlib import Path

from sqlalchemy import create_engine, text

from nomos.ingestion.history import Epoch, epochs, load_amendments
from nomos.ingestion.norms import manifest_paths
from nomos.ingestion.parser import Article, validate


def _versions(article: Article, periods: list[Epoch]) -> list[dict]:
    """The rows of an article, the wording of the page last; without periods, only that one."""
    current = {"heading_path": article.heading_path, "text": article.text, "content_sha256": article.content_sha256,
               "source_status": article.source_status, "valid_from": None, "valid_to": None, "legal_status": None,
               "fonte_alteracao": None}
    rows = [{**current, "valid_from": item.valid_from, "valid_to": item.valid_to, "legal_status": item.legal_status,
             "fonte_alteracao": item.fonte_alteracao,
             **({"text": item.text, "content_sha256": sha256(item.text.encode()).hexdigest(),
                 "source_status": "historico"} if item.valid_to else {})} for item in periods]
    return rows or [current]


def _periods(key: str, article: Article, history: dict) -> list[Epoch]:
    """A new amendment must not hold the daily update: its articles go without history until its date is filed."""
    try:
        return epochs(article, key, history)
    except ValueError as error:
        print(f"ATENÇÃO: {key} art. {article.ref} publicado sem redações antigas: {error}", flush=True)
        return []


def publish_in_connection(connection, articles: list[Article], manifest: dict,
                          periods: dict[str, list[Epoch]] | None = None) -> str:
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
        versions = _versions(article, (periods or {}).get(article.ref, []))
        connection.execute(
            text("""
                INSERT INTO provision_version
                    (provision_id, snapshot_id, heading_path, text, content_sha256, source_status,
                     valid_from, valid_to, legal_status, fonte_alteracao)
                VALUES (:provision_id, :snapshot_id, :heading_path, :text, :content_sha256, :source_status,
                        :valid_from, :valid_to, :legal_status, :fonte_alteracao)
                ON CONFLICT DO NOTHING
            """),
            [{"provision_id": provision_id, "snapshot_id": snapshot_id, **version} for version in versions],
        )
        stored = connection.execute(
            text("""
                SELECT heading_path, text, content_sha256, source_status, valid_from, valid_to, legal_status,
                       fonte_alteracao
                FROM provision_version
                WHERE provision_id = :provision_id AND snapshot_id = :snapshot_id
                ORDER BY valid_from
            """),
            {"provision_id": provision_id, "snapshot_id": snapshot_id},
        ).mappings().all()
        if [dict(row) for row in stored] != versions:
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
    history = load_amendments(path.parents[1], path.stem)
    if history:
        # The dates shape what is stored as much as the page does: correcting one makes another snapshot.
        digest = sha256(json.dumps(history, sort_keys=True).encode()).hexdigest()
        manifest["parser_version"] += f"+{digest[:8]}"
    for key, articles in parsed.items():
        periods = {article.ref: _periods(key, article, history) for article in articles} if history else None
        publish_in_connection(connection, articles, {**manifest, **manifest["norms"][key]}, periods)
    counts = ", ".join(f"{key.upper()} ({len(articles)} articles)" for key, articles in parsed.items())
    return f"Published {counts}; SHA-256 {manifest['source_sha256']}"


def main() -> None:
    with create_engine(os.environ["DATABASE_URL"]).begin() as connection:
        for path in manifest_paths():
            print(publish_page(connection, path))


if __name__ == "__main__":
    main()
