"""Second opinion on Planalto: recent changes the Senado lists for a law and our text does not mention."""

from datetime import date, datetime, timedelta
import json
import re
from urllib.request import urlopen

URL = "https://legis.senado.leg.br/dadosabertos/legislacao/{}/{}/{}.json"
ROUTES = {"lei": "LEI", "decreto.lei": "DEL"}
URN = re.compile(r"urn:lex:br:federal:(lei|decreto\.lei):(\d{4})-\d\d-\d\d;(\d+)")
# The list also has court decisions, vetoes, regulations and exceptions, which Planalto may not annotate.
TEXT_CHANGES = {"Alteração", "Acréscimo", "Renumeração", "Revogação", "Revogação de Parte do Texto", "Supressão",
                "Revigoração de Parte do Texto"}


def missing_changes(urn: str, text: str) -> list[str]:
    """Changes from the last year whose act `text` never mentions; [] when the Senado has no route for the norm."""
    if not (match := URN.fullmatch(urn)):
        return []
    kind, year, number = match.groups()
    with urlopen(URL.format(ROUTES[kind], number, year), timeout=60) as response:
        found = json.load(response)["DetalheDocumento"].get("documentos")
    if not found:  # an unknown law is a 200 without this key
        raise ValueError(f"O Senado não encontrou a norma {urn}")
    return compare(found["documento"][0], text, date.today())


def compare(document: dict, text: str, today: date) -> list[str]:
    missing = []
    for change in (document["vides"] or {}).get("vide", []):
        act = change["nomeNormaPosterior"].rpartition(" de ")[0]
        signed = datetime.strptime(change["datAssinatura"], "%d/%m/%Y").date()
        # By 180 days a provisional measure has lapsed or become a law, and Planalto may drop its mention.
        window = timedelta(days=180 if act.startswith("Medida Provisória") else 365)
        articles = dict.fromkeys(item["dispositivo"].split(",")[0].strip().replace("Art.", "art.")
                                 for item in (change["itens"] or {}).get("item", [])
                                 if item["comentario"] in TEXT_CHANGES)
        # "Lei nº 14.879, de 2024" or "Lei nº 14.879, de 4 de junho de 2024"
        mention = re.escape(act).replace("nº", "n.{0,3}") + rf"\b.{{0,30}}{signed.year}"
        if articles and signed >= today - window and not re.search(mention, text, re.I):
            missing.append(f"{act}, de {signed.year} ({', '.join(articles)})")
    return missing
