"""Citation candidates shared by retrieval and validation."""

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from nomos.retrieval.evidence_menu import EvidenceMenu, PassageScore


@dataclass
class Candidate:
    id: str
    source_type: str
    source_version_id: str
    content_sha256: str
    text: str
    label: str
    urn: str | None = None
    norm: str | None = None
    article_ref: str | None = None
    source_url: str | None = None
    document_id: str | None = None
    document_version_id: str | None = None
    page_no: int | None = None
    valid_from: date | None = None  # None: a law without verified history
    valid_to: date | None = None
    fonte_alteracao: str | None = None
    score: float = 0.0
    similarity: float | None = None
    rerank_score: float | None = None
    rerank_model: str | None = None
    rerank_revision: str | None = None

    menu: "EvidenceMenu | None" = None
    passage_scores: "tuple[PassageScore, ...]" = ()
    approved_quote_indices: tuple[int, ...] | None = None

    def valid_on(self, day: date) -> bool:
        return self.valid_from is None or self.valid_from <= day and (self.valid_to is None or day < self.valid_to)

    def citable_text(self) -> str:
        """Chunk text a citation may quote: legislation chunks drop the retrieval-only header."""
        return without_context_header(self.text, self.label) if self.source_type == "legislation" else self.text


def without_context_header(text: str, label: str) -> str:
    # Legislation chunks start with "<label> — <heading path>" (index_corpus); the article text does not.
    head, newline, body = text.partition("\n")
    return body if newline and head.startswith(label + " — ") else text
