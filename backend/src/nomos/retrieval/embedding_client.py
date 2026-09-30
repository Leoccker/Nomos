"""Typed boundary for the on-machine embedding service."""

from dataclasses import dataclass
import math
import os

import httpx


@dataclass(frozen=True)
class Embeddings:
    model: str
    revision: str
    vectors: list[list[float]]


def embed(texts: list[str], *, kind: str = "passage") -> Embeddings:
    if not texts:
        raise ValueError("No texts to embed")
    if kind not in {"passage", "query"}:
        raise ValueError("Invalid embedding kind")
    base_url = os.environ.get("NOMOS_EMBEDDING_URL", "http://embeddings:8001").rstrip("/")
    vectors: list[list[float]] = []
    identity: tuple[str, str] | None = None
    # The first request may download and initialize the local model.
    with httpx.Client(timeout=float(os.environ.get("NOMOS_EMBEDDING_TIMEOUT", "900"))) as client:
        for start in range(0, len(texts), 16):
            batch = texts[start:start + 16]
            response = client.post(base_url + "/embed", json={"texts": [f"{kind}: {value}" for value in batch]})
            response.raise_for_status()
            result = response.json()
            candidate = (str(result["model"]), str(result["revision"]))
            if identity is not None and candidate != identity:
                raise ValueError("Embedding model changed during batch")
            identity = candidate
            batch_vectors = result["vectors"]
            if len(batch_vectors) != len(batch) or any(len(vector) != 384 or
                any(not math.isfinite(float(item)) for item in vector) for vector in batch_vectors):
                raise ValueError("Invalid local embedding response")
            vectors.extend(batch_vectors)
    assert identity is not None
    return Embeddings(*identity, vectors)
