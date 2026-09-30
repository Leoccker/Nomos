FROM python:3.12-slim AS base

WORKDIR /app
COPY pyproject.toml alembic.ini ./
COPY src ./src
COPY alembic ./alembic
COPY data ./data
RUN pip install --no-cache-dir .

CMD ["uvicorn", "nomos.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS worker
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/*
CMD ["python", "-m", "nomos.documents.worker"]

FROM base AS embeddings
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir 'sentence-transformers>=5.1,<6'
ENV HF_HOME=/models
CMD ["uvicorn", "nomos.retrieval.embedding_service:app", "--host", "0.0.0.0", "--port", "8001"]
