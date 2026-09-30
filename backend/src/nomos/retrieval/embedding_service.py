"""Local multilingual E5 embedding service; no hosted content inference."""

from functools import lru_cache
from pathlib import Path
from threading import Lock
import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

MODEL = "intfloat/multilingual-e5-small"
DIMENSION = 384
lock = Lock()
app = FastAPI(title="Nomos local embeddings")


class EmbedRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=32)


@lru_cache(maxsize=1)
def model_and_revision():
    with lock:
        from huggingface_hub import snapshot_download
        from sentence_transformers import SentenceTransformer

        path = Path(snapshot_download(
            MODEL, revision=os.environ.get("NOMOS_EMBEDDING_REVISION", "main"),
            allow_patterns=["*.json", "*.txt", "*.model", "*.safetensors"],
        ))
        model = SentenceTransformer(str(path), device="cpu")
        model.max_seq_length = 512
        if model.get_sentence_embedding_dimension() != DIMENSION:
            raise RuntimeError("Unexpected embedding dimension")
        return model, path.name


@app.get("/health/live")
def live() -> dict:
    return {"status": "ok"}


@app.post("/embed")
def embed(payload: EmbedRequest) -> dict:
    if sum(len(value) for value in payload.texts) > 64000 or any(not value.strip() for value in payload.texts):
        raise HTTPException(422, "Invalid embedding input")
    model, revision = model_and_revision()
    vectors = model.encode(payload.texts, batch_size=8, normalize_embeddings=True,
                           show_progress_bar=False).tolist()
    return {"model": MODEL, "revision": revision, "vectors": vectors}
