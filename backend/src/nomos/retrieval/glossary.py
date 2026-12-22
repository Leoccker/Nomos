"""Curated doctrinal terms mapped to literal anchors in public provisions; never touches private data."""
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import unicodedata

from nomos.ingestion.norms import norms


def default_path() -> Path:
    packaged = Path(os.environ.get("NOMOS_GLOSSARY_PATH", "/app/data/glossary/cf.json"))
    return packaged if packaged.exists() else Path(__file__).resolve().parents[3] / "data/glossary/cf.json"


@dataclass(frozen=True)
class Provision:
    norm: str
    article_ref: str
    anchor: str


@dataclass(frozen=True)
class Entry:
    term: str
    variants: tuple[str, ...]
    provisions: tuple[Provision, ...]
    source: str
    review_status: str


@dataclass(frozen=True)
class Glossary:
    version: str
    sha256: str
    entries: tuple[Entry, ...]


def normalize(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value.casefold())
    return " ".join(re.findall(r"\w+", "".join(char for char in folded if not unicodedata.combining(char))))


def parse_glossary(raw: bytes) -> Glossary:
    data = json.loads(raw)
    entries = []
    for row in data["entries"]:
        provisions = tuple(Provision(item["norm"], item["article_ref"], item["anchor"]) for item in row["provisions"])
        entry = Entry(row["term"], tuple(row.get("variants", ())), provisions, row.get("source", ""), row["review_status"])
        if (not normalize(entry.term) or not provisions or entry.review_status not in {"draft", "reviewed"}
                or entry.review_status == "reviewed" and not entry.source.strip()
                or any(item.norm not in norms() or not item.article_ref or not item.anchor.strip()
                       for item in provisions)):
            raise ValueError(f"Invalid glossary entry: {row.get('term')!r}")
        entries.append(entry)
    names = [normalize(name) for entry in entries for name in (entry.term, *entry.variants)]
    if len(names) != len(set(names)):
        raise ValueError("Glossary terms and variants must be unique")
    return Glossary(str(data["version"]), hashlib.sha256(raw).hexdigest(), tuple(entries))


@lru_cache(maxsize=1)
def load_glossary() -> Glossary:
    return parse_glossary(default_path().read_bytes())


def validate_against(glossary: Glossary, parsed: dict) -> None:
    """Every anchor must be literal text of a current article in the pinned snapshot."""
    for entry in glossary.entries:
        for item in entry.provisions:
            article = next((value for value in parsed[item.norm] if value.ref == item.article_ref), None)
            if article is None or article.source_status != "texto_consolidado" or item.anchor not in article.text:
                raise ValueError(f"{entry.term}: anchor not found in {item.norm} art. {item.article_ref}")


def expand_for_scoring(question: str, glossary: Glossary) -> str:
    """Appends each matched term's statutory wording so the reranker sees the meaning in the law's own words."""
    meanings = [f"{entry.term}: " + "; ".join(item.anchor for item in entry.provisions)
                for entry in match_terms(question, glossary)]
    return f"{question} [{' | '.join(meanings)}]" if meanings else question


def match_terms(question: str, glossary: Glossary) -> list[Entry]:
    text = f" {normalize(question)} "
    found = []
    for name, entry in sorted(((normalize(name), entry) for entry in glossary.entries
                               for name in (entry.term, *entry.variants)), key=lambda pair: -len(pair[0])):
        position = text.find(f" {name} ")
        # The longest name wins; a shorter one inside an already matched span is ignored.
        if position >= 0 and entry not in found:
            found.append(entry)
            text = text[:position] + " " * (len(name) + 2) + text[position + len(name) + 2:]
    return found
