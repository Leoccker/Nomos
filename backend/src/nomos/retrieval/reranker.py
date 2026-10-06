"""Local cross-encoder boundary; scores represent relevance, not legal entailment."""

from dataclasses import dataclass, replace
import math
import os
from urllib.parse import urlsplit

import httpx

from nomos.retrieval.evidence_menu import build_menu, PassageScore
from nomos.retrieval.models import Candidate
from nomos.retrieval.query import article_reference


@dataclass(frozen=True)
class Scores:
    model: str
    revision: str
    values: list[float]

    def __post_init__(self):
        if not isinstance(self.model, str) or not isinstance(self.revision, str) or not self.model or not self.revision or any(
                type(value) not in {int, float} or not math.isfinite(value) for value in self.values):
            raise ValueError("Invalid reranker response")


def score_passages(question: str, passages: list[str]) -> Scores:
    url = os.environ.get("NOMOS_RERANKER_URL", "http://reranker:8002").rstrip("/")
    destination = urlsplit(url)
    if (destination.scheme != "http" or destination.hostname not in {"reranker", "localhost", "127.0.0.1", "::1"}
            or destination.username or destination.password or destination.path or destination.query or destination.fragment):
        raise ValueError("Reranker destination must be an approved local service")
    values = []
    identity = None
    with httpx.Client(timeout=900, trust_env=False) as client:
        for start in range(0, len(passages), 16):
            batch = passages[start:start + 16]
            response = client.post(url + "/rerank", json={"question": question, "passages": batch})
            response.raise_for_status()
            payload = response.json()
            result = Scores(payload["model"], payload["revision"], payload["scores"])
            current = (result.model, result.revision)
            if len(result.values) != len(batch) or identity is not None and current != identity:
                raise ValueError("Reranker identity or response size changed")
            identity = current
            values.extend(result.values)
    if identity is None:
        raise ValueError("No passages to rerank")
    return Scores(*identity, values)


def score_options(question: str, candidates: list[Candidate], *, scoring_query: str | None = None) -> list[Candidate]:
    """Scores every literal option of the given candidates, keeping their order and leaving the originals intact."""
    items = [replace(item, rerank_score=None, rerank_model=None, rerank_revision=None, passage_scores=(), approved_quote_indices=None)
             for item in candidates]
    owners = []
    passages = []
    for index, item in enumerate(items):
        for option in build_menu(item).options:
            owners.append((index, option))
            passages.append(option.text)
    if passages:
        scores = score_passages(scoring_query or question, passages)
        if len(scores.values) != len(passages):
            raise ValueError("Invalid number of passage scores")
        for (index, option), value in zip(owners, scores.values):
            item = items[index]
            item.rerank_score = max(item.rerank_score, value) if item.rerank_score is not None else value
            item.rerank_model, item.rerank_revision = scores.model, scores.revision
            item.passage_scores += (PassageScore(item.id, option.index, option.sha256, value, scores.model, scores.revision),)
    return items


def rerank(question: str, candidates: list[Candidate], *, limit: int = 30, pinned=frozenset(),
           scoring_query: str | None = None) -> list[Candidate]:
    items = score_options(question, candidates[:limit], scoring_query=scoring_query)
    reference = article_reference(question)
    def key(item):
        exact = reference and item.source_type == "legislation" and item.article_ref == reference[0] and (
            reference[1] is None or item.norm == reference[1])
        # Pinned glossary hits keep their place ahead of model scores, like explicit articles.
        return (not (bool(exact) or item.id in pinned), -(item.rerank_score if item.rerank_score is not None else -math.inf), item.id)
    return sorted(items, key=key)
