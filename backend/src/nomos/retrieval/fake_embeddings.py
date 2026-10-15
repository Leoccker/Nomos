"""Deterministic test adapter only. Never use these vectors for quality claims."""

from hashlib import sha256
import math
import re

from fastapi import FastAPI
from pydantic import BaseModel

from nomos.retrieval.embedding_client import DIMENSION

app = FastAPI()


class Request(BaseModel):
    texts: list[str]


def vector(value: str) -> list[float]:
    result = [0.0] * DIMENSION
    for word in re.findall(r"\w+", value.casefold()):
        index = int.from_bytes(sha256(word.encode()).digest()[:4], "big") % DIMENSION
        result[index] += 1.0
    magnitude = math.sqrt(sum(item * item for item in result)) or 1.0
    return [item / magnitude for item in result]


@app.post("/embed")
def embed(payload: Request) -> dict:
    return {"model": "deterministic-test-only", "revision": "v1", "vectors": [vector(x) for x in payload.texts]}
