"""Read-only article navigation and lexical search for the laws of the public corpus."""

from dataclasses import asdict
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from nomos.db import get_engine
from nomos.ingestion.norms import norm_of, norms, transition_rule, urns
from nomos.retrieval.public_candidates import FIRST_DAY, IN_FORCE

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
    source_status: Literal["texto_consolidado", "revogado", "historico"]
    excerpt: str


class Transition(BaseModel):
    norm: str
    norm_label: str
    article_ref: str


class Period(BaseModel):
    """When a wording applied; all empty in a law without verified history."""
    valid_from: date | None
    valid_to: date | None
    legal_status: Literal["vigente", "revogado", "sem_vigencia"] | None
    fonte_alteracao: str | None


class ArticleVersion(Period):
    source_version_id: int


class ArticleDetail(ArticleSummary, Period):
    text: str
    source_url: str
    source_sha256: str
    transition: Transition | None = None
    versions: list[ArticleVersion]  # oldest first; empty without history


def _urn(key: str) -> str:
    if key not in norms():
        raise HTTPException(status_code=404, detail="Unknown norm")
    return norms()[key].urn


def _article(row, as_of: date | None = None) -> dict:
    norm = norm_of(row["norm_urn"])
    rule = None if row.get("valid_to") else transition_rule(norm.key, row["article_ref"], as_of)
    return {**row, "norm": norm.key, "norm_label": norm.label, "unit": norm.unit, "transition": rule and {
        "norm": rule[0].key, "norm_label": rule[0].label, "article_ref": rule[1]}}


_DETAIL = """SELECT n.urn AS norm_urn, p.urn, p.article_ref, pv.heading_path,
       pv.id AS source_version_id, pv.content_sha256, pv.source_status,
       left(pv.text, 320) AS excerpt, pv.text, ns.source_url, ns.source_sha256,
       pv.valid_from, pv.valid_to, pv.legal_status, pv.fonte_alteracao, pv.provision_id, pv.snapshot_id
    FROM provision_version pv JOIN provision p ON p.id = pv.provision_id
    JOIN norm n ON n.id = p.norm_id JOIN norm_snapshot ns ON ns.id = pv.snapshot_id"""


def _detail(connection, where: str, params: dict, as_of: date | None = None) -> dict:
    row = connection.execute(text(f"{_DETAIL} WHERE {where}"), params).mappings().one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Article not found")
    versions = connection.execute(text("""
        SELECT id AS source_version_id, valid_from, valid_to, legal_status, fonte_alteracao FROM provision_version
        WHERE provision_id = :provision AND snapshot_id = :snapshot AND valid_from IS NOT NULL ORDER BY valid_from
    """), {"provision": row["provision_id"], "snapshot": row["snapshot_id"]}).mappings().all()
    return {**_article(row, as_of), "versions": versions}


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
                    AND pv.valid_to IS NULL
                JOIN norm AS n ON n.id = p.norm_id
                WHERE n.urn = :norm_urn
                ORDER BY CAST(split_part(p.article_ref, '-', 1) AS integer), p.article_ref
                LIMIT :limit OFFSET :offset
            """),
            {"norm_urn": _urn(norm), "limit": limit, "offset": offset},
        ).mappings().all()
    return [_article(row) for row in rows]


@router.get("/articles/{article_ref}", response_model=ArticleDetail)
def get_article(article_ref: str, norm: str = "cf", as_of: date | None = Query(default=None, ge=FIRST_DAY)) -> dict:
    """The wording the page shows today or, with a date, the one of that day (with no text when it is not known)."""
    period = ("(pv.valid_from IS NULL OR daterange(pv.valid_from, pv.valid_to) @> CAST(:as_of AS date))" if as_of
              else "pv.valid_to IS NULL")
    with get_engine().connect() as connection:
        return _detail(connection, f"ns.active AND n.urn = :norm_urn AND p.article_ref = :article_ref AND {period}",
                       {"norm_urn": _urn(norm), "article_ref": article_ref.upper(), "as_of": as_of}, as_of)


@router.get("/search", response_model=list[ArticleSummary])
def search_articles(
    q: str = Query(min_length=2, max_length=200),
    norm: str = "all",
    limit: int = Query(default=10, ge=1, le=50),
    as_of: date | None = Query(default=None, ge=FIRST_DAY),
) -> list[dict]:
    with get_engine().connect() as connection:
        rows = connection.execute(
            text(f"""
                SELECT n.urn AS norm_urn, p.urn, p.article_ref, pv.heading_path,
                       pv.id AS source_version_id, pv.content_sha256, pv.source_status,
                       left(pv.text, 320) AS excerpt
                FROM provision AS p
                JOIN norm_snapshot AS ns ON ns.norm_id = p.norm_id AND ns.active
                JOIN provision_version AS pv ON pv.provision_id = p.id AND pv.snapshot_id = ns.id
                JOIN norm AS n ON n.id = p.norm_id
                WHERE n.urn = ANY(:urns)
                  AND {IN_FORCE}
                  AND to_tsvector('portuguese', pv.text) @@ websearch_to_tsquery('portuguese', :query)
                ORDER BY ts_rank_cd(
                    to_tsvector('portuguese', pv.text),
                    websearch_to_tsquery('portuguese', :query)
                ) DESC, p.article_ref
                LIMIT :limit
            """),
            {"urns": urns() if norm == "all" else [_urn(norm)], "query": q, "limit": limit,
             "as_of": as_of or date.today()},
        ).mappings().all()
    return [_article(row) for row in rows]


@router.get("/versions/{version_id}", response_model=ArticleDetail)
def get_article_version(version_id: int) -> dict:
    """Read the immutable version named by a citation, even after a new import."""
    with get_engine().connect() as connection:
        return _detail(connection, "pv.id = :id AND n.urn = ANY(:urns)", {"id": version_id, "urns": urns()})
