"""Typed boundary for gemini-embedding-2, or the deterministic adapter that tests point NOMOS_EMBEDDING_URL at."""

from dataclasses import dataclass
import math
import os
import time

import httpx

MODEL = "gemini-embedding-2"
DIMENSION = 768


@dataclass(frozen=True)
class Embeddings:
    model: str
    revision: str
    vectors: list[list[float]]


def _check(vectors: list, expected: int) -> None:
    if len(vectors) != expected or any(len(vector) != DIMENSION or
                                       any(not math.isfinite(float(item)) for item in vector) for vector in vectors):
        raise ValueError("Invalid embedding response")


def embed(texts: list[str], *, kind: str = "passage") -> Embeddings:
    if not texts:
        raise ValueError("No texts to embed")
    if kind not in {"passage", "query"}:
        raise ValueError("Invalid embedding kind")
    adapter = os.environ.get("NOMOS_EMBEDDING_URL", "").strip()
    return _adapter(adapter, texts, kind) if adapter else _gemini(texts, kind)


def _adapter(base_url: str, texts: list[str], kind: str) -> Embeddings:
    vectors: list[list[float]] = []
    identity: tuple[str, str] | None = None
    with httpx.Client(timeout=60.0) as client:
        for start in range(0, len(texts), 16):
            batch = texts[start:start + 16]
            response = client.post(base_url.rstrip("/") + "/embed", json={"texts": [f"{kind}: {value}" for value in batch]})
            response.raise_for_status()
            result = response.json()
            candidate = (str(result["model"]), str(result["revision"]))
            if identity is not None and candidate != identity:
                raise ValueError("Embedding model changed during batch")
            identity = candidate
            _check(result["vectors"], len(batch))
            vectors.extend(result["vectors"])
    assert identity is not None
    return Embeddings(*identity, vectors)


def _gemini(texts: list[str], kind: str) -> Embeddings:
    # Every case, confidential included, embeds through Google (ADR-002, 2026-10-15); generation stays gated by
    # EgressPolicy. The deployment must still approve egress before any text leaves the machine.
    if os.environ.get("NOMOS_HOSTED_EGRESS_APPROVED") != "true":
        raise RuntimeError("Hosted embeddings require NOMOS_HOSTED_EGRESS_APPROVED=true")
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Gemini embeddings are not configured")
    task = "RETRIEVAL_QUERY" if kind == "query" else "RETRIEVAL_DOCUMENT"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:batchEmbedContents"
    vectors: list[list[float]] = []
    with httpx.Client(timeout=60.0) as client:
        for start in range(0, len(texts), 100):
            batch = texts[start:start + 100]
            body = {"requests": [{"model": f"models/{MODEL}", "content": {"parts": [{"text": value}]},
                                  "taskType": task, "outputDimensionality": DIMENSION} for value in batch]}
            # 429 and 5xx are transient: retry twice before failing the request.
            for delay in (2, 4, None):
                response = client.post(url, headers={"x-goog-api-key": key}, json=body)
                if (response.status_code != 429 and response.status_code < 500) or delay is None:
                    break
                time.sleep(delay)
            response.raise_for_status()
            values = [item["values"] for item in response.json()["embeddings"]]
            _check(values, len(batch))
            # Reduced Gemini dimensions are not unit length; cosine search expects normalized vectors.
            vectors.extend([item / (math.sqrt(sum(x * x for x in vector)) or 1.0) for item in vector]
                           for vector in values)
    # The hosted API exposes no snapshot revision; the requested dimension is part of the identity.
    return Embeddings(MODEL, f"{DIMENSION}d", vectors)
