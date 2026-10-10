from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from nomos.api.corpus import router as corpus_router
from nomos.api.cases import router as cases_router
from nomos.api.documents import router as documents_router
from nomos.api.chat import router as chat_router
from nomos.api.laws import router as laws_router
from nomos.security.auth import router as auth_router
from nomos.db import get_engine

app = FastAPI(title="Nomos API", version="0.1.0")
app.include_router(corpus_router)
app.include_router(auth_router)
app.include_router(cases_router)
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(laws_router)


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def ready() -> dict[str, str]:
    try:
        with get_engine().connect() as connection:
            installed = connection.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
            ).scalar_one()
    except (SQLAlchemyError, KeyError) as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error

    if not installed:
        raise HTTPException(status_code=503, detail="pgvector extension is unavailable")
    return {"status": "ok", "database": "ready", "vector": "ready"}
