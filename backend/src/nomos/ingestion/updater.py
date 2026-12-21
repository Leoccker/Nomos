"""Keep CF/ADCT current by itself: check Planalto daily and publish text and index together."""

import argparse
from http.client import HTTPException
import json
import os
import time

from sqlalchemy import create_engine, text

from nomos.ingestion.constitution import ADCT_URN, CF_URN, validate
from nomos.ingestion.constitution_cli import publish
from nomos.ingestion.planalto import DATA, refresh
from nomos.retrieval.index_corpus import build_index

DAY, HOUR = 86_400, 3_600


def run_once(engine) -> None:
    try:
        print(refresh() or "Nada mudou no Planalto.", flush=True)
        checked = True
    except (ValueError, OSError, HTTPException) as error:
        print(f"ATENÇÃO: atualização recusada, a versão publicada continua valendo. {error}", flush=True)
        checked = False
    # One transaction: readers keep the old text and index until the new ones are complete.
    with engine.begin() as connection:
        published = connection.execute(text("""SELECT count(*) FROM norm n JOIN norm_snapshot ns
            ON ns.norm_id=n.id AND ns.active WHERE n.urn IN (:cf,:adct)"""),
            {"cf": CF_URN, "adct": ADCT_URN}).scalar_one()
        # A rebuilt image may carry an older snapshot than the database; unchecked, it only fills an empty one.
        if checked or published < 2:
            manifest = json.loads((DATA / "manifests/constitution.json").read_text(encoding="utf-8"))
            publish(connection, validate((DATA / "raw" / manifest["source_file"]).read_bytes(), manifest), manifest)
        print(build_index(connection), flush=True)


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
