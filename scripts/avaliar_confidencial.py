"""Measures what the evidence-only mode shows on two fictitious cases; run it only against a disposable database.

DATABASE_URL must be the admin one: the script creates a user and a case, sends the fictitious texts to the
configured embedding service, and deletes both rows at the end.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import text

from nomos.db import get_engine
from nomos.retrieval.chunking import split_text
from nomos.retrieval.hybrid import retrieve
from nomos.security.context import RequestContext

ROOT = Path(__file__).resolve().parents[1]
OFF_TOPIC = ["Qual a previsão do tempo para amanhã?", "Como faço um bolo de cenoura?",
             "Quem ganhou a Copa do Mundo de 2002?", "Qual a capital da Austrália?",
             "Como trocar o pneu de um carro?", "Qual o melhor celular para comprar?",
             "Quais são os planetas do sistema solar?", "Me recomende um filme de comédia",
             "Qual a cotação do dólar hoje?", "Como aprender a tocar violão?"]


def load(cases: list[dict], user: UUID, case: UUID) -> None:
    # Both stories share one case, so each question also competes with the other story's pages.
    with get_engine().begin() as conn:
        conn.execute(text("INSERT INTO app_user(id,email,password_hash) VALUES(:id,:email,'x')"),
                     {"id": user, "email": f"{user}@example.org"})
        conn.execute(text("INSERT INTO legal_case(id,owner_id,title) VALUES(:id,:user,'Avaliação')"),
                     {"id": case, "user": user})
        for document in (item for story in cases for item in story["documents"]):
            ids = {"id": uuid4(), "version": uuid4(), "case": case, "user": user, "name": document["name"]}
            conn.execute(text("INSERT INTO document(id,case_id,name,created_by) VALUES(:id,:case,:name,:user)"), ids)
            conn.execute(text("""INSERT INTO document_version(id,case_id,document_id,version_no,original_name,media_type,
                blob_key,source_sha256,byte_size,processing_status)
                VALUES(:version,:case,:id,1,:name,'text/plain',:key,:sha,1,'ready')"""),
                {**ids, "key": str(ids["version"]), "sha": "0" * 64})
            conn.execute(text("UPDATE document SET current_version_id=:version WHERE id=:id"), ids)
            for page_no, page in enumerate(document["pages"], 1):
                for chunk_no, chunk in enumerate(split_text(page), 1):
                    conn.execute(text("""INSERT INTO private_chunk(id,case_id,version_id,page_no,chunk_no,text,content_sha256)
                        VALUES(:chunk,:case,:version,:page,:number,:text,:sha)"""),
                        {**ids, "chunk": uuid4(), "page": page_no, "number": chunk_no, "text": chunk,
                         "sha": sha256(chunk.encode()).hexdigest()})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("case", "all"), default="case")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    cases = json.loads((ROOT / "backend/data/eval/confidential_cases.json").read_text(encoding="utf-8"))["cases"]
    user, case = uuid4(), uuid4()
    context = RequestContext(user, UUID(int=0))

    def ask(row: dict) -> dict:
        found, meta = retrieve(context, case, row["question"], args.scope, limit=40)
        # The same selection the chat shows without a written answer.
        shown = [item for item in found[:5] if meta["sufficient"]
                 and item.source_type in meta.get("approved_sources", (item.source_type,))]
        rank = next((place for place, item in enumerate(found, 1) if row["anchor"] and row["anchor"] in item.text), None)
        return {**row, "rank": rank, "documents": any(item.source_type == "case_document" for item in shown),
                "right_page": bool(row["anchor"]) and any(row["anchor"] in item.text for item in shown)}

    load(cases, user, case)
    try:
        retrieve(context, case, "aquecimento", args.scope)  # embeds the pages once, before the parallel questions
        groups = {**{story["title"]: story["questions"] for story in cases},
                  "assunto alheio": [{"question": question, "anchor": None} for question in OFF_TOPIC]}
        with ThreadPoolExecutor(4) as pool:
            for title, questions in groups.items():
                rows = list(pool.map(ask, questions))
                wanted = [row for row in rows if row["anchor"]]
                others = [row for row in rows if not row["anchor"]]
                print(json.dumps({"grupo": title, "escopo": args.scope, "com_resposta": len(wanted),
                                  "pagina_certa_1": sum(row["rank"] == 1 for row in wanted),
                                  "pagina_certa_top5": sum((row["rank"] or 99) <= 5 for row in wanted),
                                  "pagina_certa_mostrada": sum(row["right_page"] for row in wanted),
                                  "sem_resposta": len(others),
                                  "sem_resposta_mostra_documentos": sum(row["documents"] for row in others)},
                                 ensure_ascii=False))
                if args.verbose:
                    for row in rows:
                        print("  ", row["rank"], row["right_page"], row["documents"], row["question"])
    finally:
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM legal_case WHERE id=:id"), {"id": case})
            conn.execute(text("DELETE FROM app_user WHERE id=:id"), {"id": user})


if __name__ == "__main__":
    main()
