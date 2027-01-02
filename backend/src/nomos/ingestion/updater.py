"""Keep the laws current by itself: check Planalto daily and publish text and index together."""

import argparse
from http.client import HTTPException
import json
import os
import time

from sqlalchemy import create_engine, text

from nomos.ingestion.cli import publish_page
from nomos.ingestion.norms import by_hand, manifest_paths
from nomos.ingestion.parser import Paragraphs
from nomos.ingestion.planalto import refresh
from nomos.ingestion.senado import missing_changes
from nomos.retrieval.index_corpus import build_index

DAY, HOUR = 86_400, 3_600


def compare_with_senado(path) -> None:
    """Only warns: the list has gaps of its own, so it never holds a publication."""
    manifest = json.loads(path.read_text(encoding="utf-8"))
    parser = Paragraphs()
    parser.feed((path.parents[1] / "raw" / manifest["source_file"]).read_bytes().decode(manifest["encoding"]))
    page = "\n".join(whole for whole, _ in parser.paragraphs)
    for key, spec in manifest["norms"].items():
        try:
            for change in missing_changes(spec["norm_urn"], page):
                print(f"ATENÇÃO: {key}: o Senado lista uma alteração que o Planalto não mostra: {change}", flush=True)
        except Exception as error:  # an outage or a changed format there says nothing about our text
            print(f"{key}: não foi possível conferir com o Senado. {type(error).__name__}: {error}", flush=True)


def _urns(paths) -> list[str]:
    return [spec["norm_urn"] for path in paths
            for spec in json.loads(path.read_text(encoding="utf-8"))["norms"].values()]


def mark_unchecked(connection, paths) -> None:
    """Readers see since when the text may be out of date; the first failure sets the date."""
    connection.execute(text("UPDATE norm SET unchecked_since=coalesce(unchecked_since,current_date) "
                            "WHERE urn=ANY(:urns)"), {"urns": _urns(paths)})


def run_once(engine) -> None:
    checked = set()
    for path in manifest_paths():
        if by_hand(path):
            checked.add(path)  # the repository is its source
            continue
        try:
            print(refresh(path) or f"{path.stem}: nada mudou no Planalto.", flush=True)
            checked.add(path)
        except (ValueError, OSError, HTTPException) as error:
            print(f"ATENÇÃO: {path.stem}: atualização recusada, a versão publicada continua valendo. {error}", flush=True)
        compare_with_senado(path)
    try:
        publish(engine, checked)
    except Exception:
        with engine.begin() as connection:
            mark_unchecked(connection, manifest_paths())
        raise


def publish(engine, checked: set) -> None:
    # One transaction: readers keep the old text and index until the new ones are complete.
    with engine.begin() as connection:
        published = set(connection.execute(text(
            "SELECT n.urn FROM norm n JOIN norm_snapshot ns ON ns.norm_id=n.id AND ns.active")).scalars())
        for path in manifest_paths():
            # A rebuilt image may carry an older snapshot than the database; unchecked, it only fills a missing law.
            if path in checked or not set(_urns([path])) <= published:
                print(publish_page(connection, path), flush=True)
        print(build_index(connection), flush=True)
        # After publishing: a law imported just now from the repository only exists from here on.
        mark_unchecked(connection, set(manifest_paths()) - checked)
        connection.execute(text("UPDATE norm SET unchecked_since=NULL WHERE urn=ANY(:urns)"), {"urns": _urns(checked)})


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--once", action="store_true")
    args = arguments.parse_args()
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    while True:
        try:
            run_once(engine)
            wait = DAY
        except Exception as error:  # the service must outlive a database or embedding outage
            if args.once:
                raise
            print(f"ERRO: nada foi publicado, nova tentativa em 1 hora. {type(error).__name__}: {error}", flush=True)
            wait = HOUR
        if args.once:
            break
        time.sleep(wait)


if __name__ == "__main__":
    main()
