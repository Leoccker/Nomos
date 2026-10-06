"""Conservative handling of short questions that refer to the current case."""

import re

from nomos.retrieval.answer import literal_options
from nomos.retrieval.models import Candidate
from nomos.retrieval.query import _terms

_GENERIC = {"explique", "explica", "resuma", "resumo", "resumir", "descreva", "descrever",
            "esse", "este", "esta", "deste", "desta", "nessa", "neste", "nesse", "dessa",
            "aplica", "relacao", "relação", "pena", "penalidade", "punição", "punicao",
            # Polite filler adds no topic: "resuma o caso para mim, por favor".
            "mim", "favor", "você", "voce", "poderia", "breve", "brevemente", "rapidamente"}
_PENALTY = {"pena", "penalidade", "punição", "punicao"}
_PENALTY_FOCUS = {"racismo", "racial", "raça", "cor", "discriminação", "crime", "pena",
                  "reclusão", "detenção", "multa", "matrícula", "inscrição", "recusa"}
_LEGAL = {"constituição", "constitucional", "cf", "adct"}
_FOCUS = {"informação", "informações", "publicidade", "sigilo", "direito", "órgãos", "públicos",
          "lei", "princípio", "constituição", "constitucional", "artigo", "acesso", "negativa"}


def case_context_intent(question: str) -> str | None:
    lowered = question.casefold()
    terms = _terms(question)
    # A short penalty follow-up can refer to the current case even without naming it.
    # A named offense follows the ordinary relevance gate.
    if terms & _PENALTY and not terms - _GENERIC:
        return "penalty"
    if not re.search(r"\b(caso|situação|situacao)\b", lowered):
        return None
    if terms - _GENERIC:
        return None
    return "legal" if any(word in terms or word in lowered.split() for word in _LEGAL) else "summary"


def contextual_claims_supported(intent: str, evidence: list[Candidate], claims: list[dict]) -> bool:
    if not any(item.source_type == "legislation" for item in evidence):
        return bool(claims)
    required = {"law", "analysis"} if intent == "penalty" else {"analysis"}
    return any(item.get("kind") in required for item in claims)


def penalty_focus_query(documents: list[Candidate]) -> str:
    """Choose the alleged conduct in case documents for a short penalty question."""
    passages: list[tuple[int, int, int, str]] = []
    for source_index, source in enumerate(documents[:5]):
        for quote_index, quote in enumerate(literal_options(source)[:8]):
            score = len(_terms(quote) & _PENALTY_FOCUS)
            if score:
                passages.append((score, -source_index, -quote_index, quote))
    return max(passages)[3][:600] if passages else focus_query(documents)


def focus_query(documents: list[Candidate]) -> str:
    passages: list[tuple[int, int, str]] = []
    for source in documents[:5]:
        for index, quote in enumerate(literal_options(source)[:8]):
            score = len(_terms(quote) & _FOCUS)
            if score:
                passages.append((score, -index, quote))
    if not passages:
        return " ".join(option for source in documents[:3] for option in literal_options(source)[:1])[:600]
    return max(passages)[2][:600]


def focus_queries(documents: list[Candidate]) -> list[str]:
    focus = focus_query(documents)
    clauses = re.split(r"\s+e\s+(?=(?:o|a|os|as)\s+(?:princípio|direito|dever|garantia))",
                       focus, flags=re.IGNORECASE)
    return [clause.strip(" .") for clause in clauses[:3] if clause.strip(" .")]


def _related_count(query_terms: set[str], source_terms: set[str]) -> int:
    return sum(1 for term in query_terms if term in source_terms or (
        len(term) >= 8 and any(len(source) >= 8 and source[:8] == term[:8]
                               for source in source_terms)))


def best_legal_clause(query: str, candidates: list[Candidate]) -> Candidate | None:
    terms = _terms(query)
    ranked = sorted(candidates, key=lambda item: (_related_count(terms, _terms(item.text)), item.score),
                    reverse=True)
    return ranked[0] if ranked and _related_count(terms, _terms(ranked[0].text)) >= 2 else None


def legal_case_overlap(documents: list[Candidate], legislation: list[Candidate]) -> bool:
    # A generic question never qualifies merely because a dense search returned some law.
    case_terms = set().union(*(_terms(item.text) for item in documents[:5])) if documents else set()
    return any(len(case_terms & _terms(item.text)) >= 3 for item in legislation[:5])
