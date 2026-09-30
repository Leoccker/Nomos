"""Read-only article navigation and lexical search for CF/1988 and ADCT."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from nomos.db import get_engine
from nomos.ingestion.constitution import ADCT_URN, CF_URN

router = APIRouter(prefix="/api/v1/corpus", tags=["corpus"])
NormKey = Literal["cf", "adct"]
SearchNormKey = Literal["cf", "adct", "all"]
URNS = {"cf": CF_URN, "adct": ADCT_URN}


class ArticleSummary(BaseModel):
    norm: NormKey
    urn: str
    article_ref: str
    heading_path: str
    source_version_id: int
    content_sha256: str
    source_status: Literal["texto_consolidado", "revogado"]
    excerpt: str


class ArticleDetail(ArticleSummary):
    text: str
    source_url: str
    source_sha256: str


@router.get("/articles", response_model=list[ArticleSummary])
def list_articles(
    norm: NormKey = "cf",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    with get_engine().connect() as connection:
        rows = connection.execute(
            text("""
                SELECT :norm AS norm, p.urn, p.article_ref, pv.heading_path,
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
            {"norm": norm, "norm_urn": URNS[norm], "limit": limit, "offset": offset},
        ).mappings().all()
    return [dict(row) for row in rows]


@router.get("/articles/{article_ref}", response_model=ArticleDetail)
def get_article(article_ref: str, norm: NormKey = "cf") -> dict:
    with get_engine().connect() as connection:
        row = connection.execute(
            text("""
                SELECT :norm AS norm, p.urn, p.article_ref, pv.heading_path,
                       pv.id AS source_version_id, pv.content_sha256, pv.source_status,
                       left(pv.text, 320) AS excerpt, pv.text,
                       ns.source_url, ns.source_sha256
                FROM provision AS p
                JOIN norm_snapshot AS ns ON ns.norm_id = p.norm_id AND ns.active
                JOIN provision_version AS pv ON pv.provision_id = p.id AND pv.snapshot_id = ns.id
                JOIN norm AS n ON n.id = p.norm_id
                WHERE n.urn = :norm_urn AND p.article_ref = :article_ref
            """),
            {"norm": norm, "norm_urn": URNS[norm], "article_ref": article_ref.upper()},
        ).mappings().one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Article not found")
    return dict(row)


@router.get("/search", response_model=list[ArticleSummary])
def search_articles(
    q: str = Query(min_length=2, max_length=200),
    norm: SearchNormKey = "all",
    limit: int = Query(default=10, ge=1, le=50),
) -> list[dict]:
    with get_engine().connect() as connection:
        rows = connection.execute(
            text("""
                SELECT CASE n.urn WHEN :cf_urn THEN 'cf' ELSE 'adct' END AS norm,
                       p.urn, p.article_ref, pv.heading_path,
                       pv.id AS source_version_id, pv.content_sha256, pv.source_status,
                       left(pv.text, 320) AS excerpt
                FROM provision AS p
                JOIN norm_snapshot AS ns ON ns.norm_id = p.norm_id AND ns.active
                JOIN provision_version AS pv ON pv.provision_id = p.id AND pv.snapshot_id = ns.id
                JOIN norm AS n ON n.id = p.norm_id
                WHERE n.urn IN (:cf_urn, :adct_urn)
                  AND (CAST(:selected_urn AS text) IS NULL OR n.urn = :selected_urn)
                  AND pv.source_status = 'texto_consolidado'
                  AND to_tsvector('portuguese', pv.text) @@ websearch_to_tsquery('portuguese', :query)
                ORDER BY ts_rank_cd(
                    to_tsvector('portuguese', pv.text),
                    websearch_to_tsquery('portuguese', :query)
                ) DESC, p.article_ref
                LIMIT :limit
            """),
            {"cf_urn": CF_URN, "adct_urn": ADCT_URN,
             "selected_urn": URNS.get(norm), "query": q, "limit": limit},
        ).mappings().all()
    return [dict(row) for row in rows]


@router.get("/versions/{version_id}", response_model=ArticleDetail)
def get_article_version(version_id: int) -> dict:
    """Read the immutable version named by a citation, even after a new import."""
    with get_engine().connect() as connection:
        row = connection.execute(text("""
            SELECT CASE n.urn WHEN :cf_urn THEN 'cf' ELSE 'adct' END AS norm,
                p.urn,p.article_ref,pv.heading_path,pv.id AS source_version_id,
                pv.content_sha256,pv.source_status,LEFT(pv.text,320) AS excerpt,
                pv.text,ns.source_url,ns.source_sha256
            FROM provision_version pv JOIN provision p ON p.id=pv.provision_id
            JOIN norm n ON n.id=p.norm_id JOIN norm_snapshot ns ON ns.id=pv.snapshot_id
            WHERE pv.id=:id AND n.urn IN (:cf_urn,:adct_urn)
        """), {"id": version_id, "cf_urn": CF_URN, "adct_urn": ADCT_URN}).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Article version not found")
    return dict(row)
