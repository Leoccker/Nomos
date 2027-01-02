"""Read-only article navigation and lexical search for the laws of the public corpus."""

from dataclasses import asdict
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from nomos.db import get_engine
from nomos.ingestion.norms import norm_of, norms, transition_rule, urns

router = APIRouter(prefix="/api/v1/corpus", tags=["corpus"])


class NormSummary(BaseModel):
    key: str
    label: str
    unit: str
    title: str
    name: str
    aliases: list[str]
    unchecked_since: date | None


class ArticleSummary(BaseModel):
    norm: str
    norm_label: str
    unit: str
    urn: str
    article_ref: str
    heading_path: str
    source_version_id: int
    content_sha256: str
    source_status: Literal["texto_consolidado", "revogado"]
    excerpt: str


class Transition(BaseModel):
    norm: str
    norm_label: str
    article_ref: str


class ArticleDetail(ArticleSummary):
    text: str
    source_url: str
    source_sha256: str
    transition: Transition | None = None


def _urn(key: str) -> str:
    if key not in norms():
        raise HTTPException(status_code=404, detail="Unknown norm")
    return norms()[key].urn


def _article(row) -> dict:
    norm = norm_of(row["norm_urn"])
    rule = transition_rule(norm.key, row["article_ref"])
    return {**row, "norm": norm.key, "norm_label": norm.label, "unit": norm.unit, "transition": rule and {
        "norm": rule[0].key, "norm_label": rule[0].label, "article_ref": rule[1]}}


@router.get("/norms", response_model=list[NormSummary])
def list_norms() -> list[dict]:
    with get_engine().connect() as connection:
        published = dict(connection.execute(text(
            "SELECT n.urn,n.unchecked_since FROM norm n JOIN norm_snapshot ns ON ns.norm_id=n.id AND ns.active"
        )).tuples().all())
    return [{**asdict(norm), "unchecked_since": published[norm.urn]} for norm in norms().values() if norm.urn in published]


@router.get("/articles", response_model=list[ArticleSummary])
def list_articles(
    norm: str = "cf",
    limit: int = Query(default=50, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    with get_engine().connect() as connection:
        rows = connection.execute(
            text("""
                SELECT n.urn AS norm_urn, p.urn, p.article_ref, pv.heading_path,
                       pv.id AS source_version_id, pv.content_sha256, pv.source_status,
                       left(pv.text, 320) AS excerpt
                FROM provision AS p
                JOIN norm_snapshot AS ns ON ns.norm_id = p.norm_id AND ns.active
                JOIN provision_version AS pv ON pv.provision_id = p.id AND pv.snapshot_id = ns.id
                JOIN norm AS n ON n.id = p.norm_id
                WHERE n.urn = :norm_urn
                ORDER BY CAST(split_part(p.article_ref, '-', 1) AS integer), p.article_ref
                LIMIT :limit OFFSET :offset
            """),
            {"norm_urn": _urn(norm), "limit": limit, "offset": offset},
        ).mappings().all()
    return [_article(row) for row in rows]


@router.get("/articles/{article_ref}", response_model=ArticleDetail)
def get_article(article_ref: str, norm: str = "cf") -> dict:
    with get_engine().connect() as connection:
        row = connection.execute(
            text("""
                SELECT n.urn AS norm_urn, p.urn, p.article_ref, pv.heading_path,
                       pv.id AS source_version_id, pv.content_sha256, pv.source_status,
                       left(pv.text, 320) AS excerpt, pv.text,
                       ns.source_url, ns.source_sha256
                FROM provision AS p
                JOIN norm_snapshot AS ns ON ns.norm_id = p.norm_id AND ns.active
                JOIN provision_version AS pv ON pv.provision_id = p.id AND pv.snapshot_id = ns.id
                JOIN norm AS n ON n.id = p.norm_id
                WHERE n.urn = :norm_urn AND p.article_ref = :article_ref
            """),
            {"norm_urn": _urn(norm), "article_ref": article_ref.upper()},
        ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Article not found")
    return _article(row)


@router.get("/search", response_model=list[ArticleSummary])
def search_articles(
    q: str = Query(min_length=2, max_length=200),
    norm: str = "all",
    limit: int = Query(default=10, ge=1, le=50),
) -> list[dict]:
    with get_engine().connect() as connection:
        rows = connection.execute(
            text("""
                SELECT n.urn AS norm_urn, p.urn, p.article_ref, pv.heading_path,
                       pv.id AS source_version_id, pv.content_sha256, pv.source_status,
                       left(pv.text, 320) AS excerpt
                FROM provision AS p
                JOIN norm_snapshot AS ns ON ns.norm_id = p.norm_id AND ns.active
                JOIN provision_version AS pv ON pv.provision_id = p.id AND pv.snapshot_id = ns.id
                JOIN norm AS n ON n.id = p.norm_id
                WHERE n.urn = ANY(:urns)
                  AND pv.source_status = 'texto_consolidado'
                  AND to_tsvector('portuguese', pv.text) @@ websearch_to_tsquery('portuguese', :query)
                ORDER BY ts_rank_cd(
                    to_tsvector('portuguese', pv.text),
                    websearch_to_tsquery('portuguese', :query)
                ) DESC, p.article_ref
                LIMIT :limit
            """),
            {"urns": urns() if norm == "all" else [_urn(norm)], "query": q, "limit": limit},
        ).mappings().all()
    return [_article(row) for row in rows]


@router.get("/versions/{version_id}", response_model=ArticleDetail)
def get_article_version(version_id: int) -> dict:
    """Read the immutable version named by a citation, even after a new import."""
    with get_engine().connect() as connection:
        row = connection.execute(text("""
            SELECT n.urn AS norm_urn,p.urn,p.article_ref,pv.heading_path,pv.id AS source_version_id,
                pv.content_sha256,pv.source_status,LEFT(pv.text,320) AS excerpt,
                pv.text,ns.source_url,ns.source_sha256
            FROM provision_version pv JOIN provision p ON p.id=pv.provision_id
            JOIN norm n ON n.id=p.norm_id JOIN norm_snapshot ns ON ns.id=pv.snapshot_id
            WHERE pv.id=:id AND n.urn=ANY(:urns)
        """), {"id": version_id, "urns": urns()}).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Article version not found")
    return _article(row)
