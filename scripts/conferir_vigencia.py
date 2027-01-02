"""Compara as redações antigas da CF e do ADCT, tiradas do Planalto, com as do normas.leg.br (Congresso).

Uso: PYTHONPATH=backend/src python scripts/conferir_vigencia.py [--pasta com cf.json e adct.json]

Não roda na CI: a rota do normas.leg.br não tem documentação oficial e pode mudar. Cada período é comparado no
meio dele, porque o normas.leg.br data as emendas pela assinatura e o Nomos pela vigência. As diferenças são para
uma pessoa ler: as duas fontes têm erros.
"""

import argparse
from collections import Counter
from datetime import date
from html import unescape
import json
from pathlib import Path
import re
from unicodedata import combining, normalize
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from nomos.ingestion.history import epochs, load_amendments
from nomos.ingestion.parser import NOTE_RE, validate

DATA = Path(__file__).resolve().parents[1] / "backend/data"
ROUTE = "https://normas.leg.br/api/public/normas?"
URNS = {"cf": "urn:lex:br:federal:constituicao:1988-10-05;1988",
        "adct": "urn:lex:br:federal:ato.disposicoes.constitucionais.transitorias:1988-10-05;1988"}


def words(text: str) -> Counter:
    plain = "".join(char for char in normalize("NFKD", NOTE_RE.sub(" ", unescape(re.sub(r"<[^>]+>", "", text))).casefold())
                    if not combining(char))
    # Os rótulos (incisos, alíneas, §§) são escritos de formas diferentes pelas duas fontes.
    return Counter(word for word in re.findall(r"[a-z]{3,}", plain) if not re.fullmatch("[ivxlc]+|art|unico|paragrafo|vigencia|regulamento|revogad[oa]", word))


def listed(value) -> list:
    return value if isinstance(value, list) else [value] if value else []


def provisions(part: dict):
    for child in listed(part.get("hasPart")):
        if isinstance(child, dict):
            yield child.get("legislationIdentifier", ""), listed(child.get("workExample"))
            yield from provisions(child)


def article_of(identifier: str) -> str | None:
    found = re.search(r"!(?:.*_)?art(\d+)(?:-(\d+))?(?=_|$)", identifier)
    return found and found[1] + (f"-{chr(64 + int(found[2]))}" if found[2] else "")


def download(norm: str) -> dict:
    query = urlencode({"urn": URNS[norm], "tipo_documento": "maior-detalhe"})
    with urlopen(Request(ROUTE + query, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as response:
        return json.load(response)


def text_on(versions: list[list[dict]], day: date) -> str:
    lines = []
    for history in versions:
        past = [item for item in history if item.get("legislationDate", "9999") <= day.isoformat()]
        if past:
            lines.append(max(past, key=lambda item: item["legislationDate"]).get("text") or "")
    return "\n".join(lines)


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    arguments.add_argument("--pasta", type=Path)
    arguments.add_argument("--tolerancia", type=int, default=3, help="palavras diferentes aceitas por período")
    args = arguments.parse_args()
    theirs: dict[tuple[str, str], list[list[dict]]] = {}
    for norm in URNS:
        page = json.loads((args.pasta / f"{norm}.json").read_text(encoding="utf-8")) if args.pasta else download(norm)
        for identifier, versions in provisions(page):
            if ref := article_of(identifier):
                theirs.setdefault((norm, ref), []).append(versions)

    manifest = json.loads((DATA / "manifests/constitution.json").read_text(encoding="utf-8"))
    history = load_amendments(DATA, "constitution")
    same = different = absent = 0
    for norm, articles in validate((DATA / "raw" / manifest["source_file"]).read_bytes(), manifest).items():
        for article in articles:
            for epoch in epochs(article, norm, history):
                if epoch.legal_status == "sem_vigencia":
                    continue
                versions = theirs.get((norm, article.ref))
                if versions is None:
                    absent += 1
                    continue
                middle = epoch.valid_from + ((epoch.valid_to or date.today()) - epoch.valid_from) / 2
                ours, other_words = words(epoch.text), words(text_on(versions, middle))
                extra, missing = ours - other_words, other_words - ours
                if extra.total() + missing.total() <= args.tolerancia:
                    same += 1
                    continue
                different += 1
                print(f"{norm} art. {article.ref}, {epoch.valid_from} a {epoch.valid_to or 'hoje'}: "
                      f"só no Nomos {extra.total()} {list(extra)[:8]}; só no normas.leg.br {missing.total()} {list(missing)[:8]}")
    print(f"\n{same} períodos iguais, {different} diferentes, {absent} sem par no normas.leg.br")


if __name__ == "__main__":
    main()
