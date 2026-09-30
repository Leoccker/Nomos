"""Citation candidates shared by retrieval and validation."""

from dataclasses import dataclass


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
    score: float = 0.0
    similarity: float = 0.0
