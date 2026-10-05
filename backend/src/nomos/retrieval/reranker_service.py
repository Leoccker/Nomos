"""Optional CPU cross-encoder service, isolated from hosted inference."""

from functools import lru_cache
from pathlib import Path
from threading import Lock
import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
lock = Lock()
app = FastAPI(title="Nomos local reranker")


class RerankRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    passages: list[str] = Field(min_length=1, max_length=16)


@lru_cache(maxsize=1)
def model_and_revision():
    from huggingface_hub import snapshot_download
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    path = Path(snapshot_download(MODEL, revision=os.environ.get("NOMOS_RERANKER_REVISION", "1427fd652930e4ba29e8149678df786c240d8825"),
                                 allow_patterns=["*.json", "*.txt", "*.model", "*.safetensors"]))
    tokenizer = AutoTokenizer.from_pretrained(str(path), local_files_only=True, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(
        str(path), local_files_only=True, trust_remote_code=False).eval()
    return tokenizer, model, path.name


def predict(question, passages, tokenizer, model):
    import torch

    inputs = tokenizer([[question, passage] for passage in passages], padding=True,
                       truncation=True, max_length=512, return_tensors="pt")
    with torch.inference_mode():
        return model(**inputs, return_dict=True).logits.view(-1).float().tolist()


@app.get("/health/live")
def live():
    return {"status": "ok"}


@app.post("/rerank")
def rerank(payload: RerankRequest):
    if not payload.question.strip() or any(not value.strip() or len(value) > 700 for value in payload.passages):
        raise HTTPException(422, "Invalid reranking input")
    with lock:
        tokenizer, model, revision = model_and_revision()
        scores = predict(payload.question, payload.passages, tokenizer, model)
    return {"model": MODEL, "revision": revision, "scores": scores}
