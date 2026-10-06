"""Query references and conservative evidence coverage."""

import re

from nomos.retrieval.glossary import normalize
from nomos.retrieval.models import Candidate

STOP = {"a", "ao", "aos", "as", "de", "da", "das", "do", "dos", "e", "em", "na", "nas", "no",
        "nos", "o", "os", "para", "por", "que", "qual", "quais", "quero", "sobre", "um", "uma",
        "é", "são", "como", "me", "diga", "pode", "ser", "se", "há", "tem", "ter", "com", "pela",
        "pelo", "direito", "constituição", "constitucional", "artigo", "art", "lei", "caso",
        "diz", "fala", "prevê", "preve", "dispõe", "dispoe", "estabelece"}


def _terms(value: str) -> set[str]:
    return {term for term in re.findall(r"[\wÀ-ÿ]+", value.casefold()) if len(term) > 2 and term not in STOP}


def quoted_expressions(question: str) -> list[str]:
    """Expressions the user quoted; a provision containing one verbatim is direct evidence."""
    return [value for value in (normalize(match) for match in re.findall(r'[“"]([^”"]{4,200})[”"]', question)) if value]


def contains_expression(text: str, expressions: list[str]) -> bool:
    padded = f" {normalize(text)} "
    return any(f" {value} " in padded for value in expressions)


def article_reference(query: str) -> tuple[str, str | None] | None:
    match = re.search(r"\bart(?:igo)?\.?\s*(\d{1,3}(?:\.\d{3})*(?:-[a-z])?)(?:º|°)?(?![\w.-])", query.casefold())
    if match is None:
        return None
    ref = match.group(1).replace(".", "").upper()
    lowered = query.casefold()
    norm = "adct" if "adct" in lowered or "disposições transitórias" in lowered else (
        "cf" if "constituição" in lowered or re.search(r"\bcf(?:/1988|/88)?\b", lowered) else None
    )
    return ref, norm


def coverage(query: str, candidates: list[Candidate], *, window: int = 3) -> float:
    terms = _terms(query)
    evidence = _terms(" ".join(item.text for item in candidates[:window]))
    reference = article_reference(query)
    if reference is None:
        return len(terms & evidence) / len(terms) if terms else 0.0
    ref, norm = reference
    if norm is None and not any(item.source_type == "legislation" for item in candidates[:window]):
        return len(terms & evidence) / len(terms) if terms else 0.0
    # Article and edition numbers identify the source; they are not topical support.
    terms.discard(ref.casefold())
    if norm == "cf":
        terms.discard("1988")
    # A different article must never satisfy a question naming a specific article.
    matched = any(item.source_type == "legislation" and item.article_ref == ref
                  and (norm is None or item.norm == norm) for item in candidates[:window])
    if not matched:
        return 0.0
    return (len(terms & evidence) + 1) / (len(terms) + 1)

