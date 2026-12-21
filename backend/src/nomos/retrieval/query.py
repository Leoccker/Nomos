"""Query references and conservative evidence coverage."""

import re

from nomos.ingestion.norms import Norm, norms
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


# What may sit between an article number and its law: "art. 5º, inciso XI, alínea a, da CF".
_QUALIFIERS = re.compile(r"(?: (?:d[aeo]s?|e|caput|incisos?|paragrafos?|unico|alineas?|lei|decreto|federal|n[o]?|"
                         r"[ivxlc]+|\d+[ao]?|[a-z]))*")


def article_reference(query: str) -> tuple[str, str | None] | None:
    match = re.search(r"\bart(?:igo)?\.?\s*(\d{1,3}(?:\.\d{3})*(?:-[a-z])?)(?:º|°)?(?![\w.-])", query.casefold())
    if match is None:
        return None
    ref = match.group(1).replace(".", "").upper()
    lowered = query.casefold()
    before, after = (f" {normalize(part)} " for part in (lowered[:match.start()], lowered[match.end():]))
    aliases = [(f" {normalize(alias)} ", key) for key, norm in norms().items() for alias in norm.aliases]
    named_after = sorted((after.find(alias), key) for alias, key in aliases if alias in after)
    named_before = sorted((before.rfind(alias), key) for alias, key in aliases if alias in before)
    # "Na Constituição, art. 5 do ADCT" is ADCT; "No CDC, art. 57 prevalece sobre a CF?" is CDC.
    if named_after and (not named_before or _QUALIFIERS.fullmatch(after[:named_after[0][0]])):
        return ref, named_after[0][1]
    return ref, named_before[-1][1] if named_before else None


def _identity_terms(norm: Norm) -> set[str]:
    """Words that name the law itself: aliases, number and year."""
    return _terms(" ".join((*norm.aliases, *re.findall(r":(\d{4})-", norm.urn))))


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
    if norm is not None:
        terms -= _identity_terms(norms()[norm])
    # A different article must never satisfy a question naming a specific article.
    matched = any(item.source_type == "legislation" and item.article_ref == ref
                  and (norm is None or item.norm == norm) for item in candidates[:window])
    if not matched:
        return 0.0
    return (len(terms & evidence) + 1) / (len(terms) + 1)

