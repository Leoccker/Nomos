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


QUOTED_RE = re.compile(r'[“"]([^”"]{4,200})[”"]')


def quoted_expressions(question: str) -> list[str]:
    """Expressions the user quoted; a provision containing one verbatim is direct evidence."""
    return [value for value in (normalize(match) for match in QUOTED_RE.findall(question)) if value]


def contains_expression(text: str, expressions: list[str]) -> bool:
    padded = f" {normalize(text)} "
    return any(f" {value} " in padded for value in expressions)


# What may sit between an article number and its law: "art. 5º, inciso XI, alínea a, da CF".
_QUALIFIERS = re.compile(r"(?: (?:d[aeo]s?|e|caput|incisos?|paragrafos?|unico|alineas?|lei|decreto|federal|n[o]?|"
                         r"[ivxlc]+|\d+[ao]?|[a-z]))*")


# "constituição em mora", "constituição de usufruto": the act of constituting, not the Constitution.
_NOT_THE_LAW = re.compile(r" constituicao (?=em mora |d[aeo]s? (?!republica |brasil |1988 ))")


def _law_mentions(text: str) -> list[tuple[int, str]]:
    """Position and key of each law named in a passage, in order."""
    text = _NOT_THE_LAW.sub(lambda match: " " * len(match[0]), f" {normalize(text)} ")
    return sorted((match.start(), key) for key, norm in norms().items() for alias in norm.aliases
                  for match in re.finditer(f"(?= {re.escape(normalize(alias))} )", text))


def named_laws(query: str) -> set[str]:
    keys = {key for _, key in _law_mentions(query)}
    return keys | {"adct"} if "cf" in keys else keys  # the ADCT is part of the Constitution


# Courts outside the corpus count too: "Súmula 7 do TST" names a source, and it is not the STJ.
_COURT = (r"(stj|stf|superior tribunal de justi[çc]a|supremo tribunal federal|t(?:st|se|nu|rf|j)[\w-]*|"
          r"tribunal (?:superior|regional|de justi[çc]a)|turma nacional)")
# "Súmula 7 do STJ", "súmulas 5 e 7/STJ", "STJ, Súmula nº 7", "Súmula Vinculante 11", "SV 11".
_SUMULA = re.compile(rf"(?:\b{_COURT}[\s,:]+)?\b(?:s[úu]mulas?(\s+vinculantes?)?|(sv))\s*(?:n(?:[º°o.]|\s)*)?"
                     r"(\d{1,3}(?:(?:,\s*|\s+e\s+)\d{1,3})*)(?![\w-]|\.\d)"
                     rf"(?:(?:\s*[/,(]\s*|\s+)(?:d[oa]\s+)?{_COURT}\b)?", re.I)


def sumula_mentions(text: str) -> list[tuple[str, str | None]]:
    """Number and source ("sv", "stj", "stf", another court) of each súmula named; None when the text does not say which court."""
    found = []
    for before, binding, short, numbers, after in _SUMULA.findall(text):
        court = (after or before).casefold()
        key = ("sv" if binding or short else "stj" if court.startswith("superior") else "stf" if court.startswith("supremo")
               else court or None)
        found.extend((str(int(number)), key) for number in re.findall(r"\d+", numbers))
    return found


def article_reference(query: str) -> tuple[str, str | None] | None:
    match = re.search(r"\bart(?:igo)?\.?\s*(\d{1,4}(?:\.\d{3})*)[º°o]?((?:-[a-z]){0,2})[º°]?(?![\w.-])", query.casefold())
    if match is None:
        # Without the court, "Súmula 7" may be the STF's or the STJ's.
        return next((mention for mention in sumula_mentions(query) if mention[1] in norms()), None)
    ref = (match.group(1).replace(".", "") + match.group(2)).upper()
    lowered = query.casefold()
    after = f" {normalize(lowered[match.end():])} "
    # A súmula named next to an article is another source, not the law of that article.
    named_after, named_before = ([item for item in _law_mentions(part) if norms()[item[1]].unit == "Art."]
                                 for part in (after, lowered[:match.start()]))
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

