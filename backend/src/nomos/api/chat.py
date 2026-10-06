"""Case-scoped conversation, immutable evidence targets and safe progress events."""

from dataclasses import replace
import json
import os
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomos.retrieval.answer import EgressPolicy, hosted_claims, response_status, verified_claims
from nomos.retrieval.contextual import best_legal_clause, case_context_intent, contextual_claims_supported, focus_queries, legal_case_overlap, penalty_focus_query
from nomos.retrieval.hybrid import Candidate, retrieve
from nomos.retrieval.models import without_context_header
from nomos.retrieval.ranking import RetrievalConfig
from nomos.security.auth import current_context
from nomos.security.context import RequestContext, audit, require_case, transaction
from nomos.security.crypto import decrypt, encrypt

router = APIRouter(prefix="/api/v1/cases/{case_id}/chat", tags=["chat"])


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    scope: str = Field(default="all", pattern="^(all|public|case)$")
    mode: str = Field(default="pergunta", pattern="^(pergunta|situacao)$")


class Feedback(BaseModel):
    vote: str = Field(pattern="^(useful|not_useful)$")


def _citation(item: Candidate) -> dict:
    return {"id": str(uuid4()), "chunk_id": item.id, "source_type": item.source_type,
            "source_version_id": item.source_version_id, "content_sha256": item.content_sha256,
            "excerpt": item.citable_text(), "quoted_text": item.citable_text(), "label": item.label, "norm": item.norm,
            "article_ref": item.article_ref, "urn": item.urn, "source_url": item.source_url,
            "document_id": item.document_id, "document_version_id": item.document_version_id,
            "page_no": item.page_no, "temporal_status": "texto_consolidado_sem_validacao_de_vigencia"
            if item.source_type == "legislation" else "versao_do_documento"}


def _stored_citation(row) -> dict:
    citation = json.loads(decrypt(row.citation_ciphertext, str(row.id).encode()))
    # Citations saved before citable_text() still carry the legislation context header.
    if citation["source_type"] == "legislation":
        for key in ("excerpt", "quoted_text"):
            citation[key] = without_context_header(citation[key], citation["label"])
    return citation


def _without_stored_headers(claims: list[dict], citations: list[dict]) -> None:
    labels = {item["id"]: item["label"] for item in citations if item["source_type"] == "legislation"}
    for claim in claims:
        for support in claim.get("supports") or []:
            if support.get("citation_id") in labels:
                support["quote"] = without_context_header(support["quote"], labels[support["citation_id"]])


def _ask(case_id: UUID, payload: Ask, context: RequestContext) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
    question = payload.question.strip()
    intent = case_context_intent(question) if payload.scope != "public" else None
    try:
        if intent:
            # Contextual answers keep their own support rules; no reranker profile was evaluated for them.
            contextual = replace(RetrievalConfig.from_env(), reranker_enabled=False)
            case_found, case_meta = retrieve(context, case_id, question, "case", config=contextual)
            law_found: list[Candidate] = []
            law_meta = None
            if case_found and payload.scope == "all":
                clauses = ([penalty_focus_query(case_found)] if intent == "penalty"
                           else focus_queries(case_found))
                for clause in clauses:
                    candidates, current_meta = retrieve(context, case_id, clause, "public", limit=12, config=contextual)
                    law_meta = current_meta
                    best = best_legal_clause(clause, candidates)
                    if best and all((item.norm, item.article_ref) != (best.norm, best.article_ref)
                                    for item in law_found):
                        law_found.append(best)
                if law_found and not legal_case_overlap(case_found, law_found):
                    law_found = []
            found = case_found[:3] + law_found[:2]
            meta = {"counts": {"case_document": case_meta["counts"]["case_document"],
                               "legislation": len(law_found)},
                    "embedding_model": case_meta["embedding_model"],
                    "embedding_revision": case_meta["embedding_revision"],
                    "coverage": law_meta["coverage"] if law_meta else case_meta["coverage"],
                    "contextual_case": True, "retrieval_policy": "contextual-" + case_meta["retrieval_policy"]}
            supported = bool(case_found) and (intent == "summary" or
                                              payload.scope == "all" and legal_case_overlap(case_found, law_found))
        else:
            found, meta = retrieve(context, case_id, question, payload.scope)
            supported = bool(found) and meta["sufficient"]
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error
    except (httpx.HTTPError, ValueError) as error:
        raise HTTPException(503, "Local retrieval is temporarily unavailable") from error
    evidence = found[:5] if supported else []
    nearest_topics = list(dict.fromkeys(item.label for item in found[:3])) if not supported else []
    claims: list[dict] = []
    # Hold the case row through hosted generation. A concurrent confidentiality update
    # must commit before this read or wait until the external call has finished.
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        confidential_row = conn.execute(text(
            "SELECT is_confidential FROM legal_case WHERE id=:id FOR SHARE"), {"id": case_id}).scalar_one_or_none()
        if confidential_row is None:
            raise HTTPException(404, "Case not found")
        confidential = bool(confidential_row)
        generator_status = "local_only" if confidential else "unconfigured"
        if evidence and not confidential:
            try:
                prompt = ("Identifique os dispositivos aplicáveis aos fatos descritos: " + question
                          if payload.mode == "situacao" else question)
                if intent == "penalty":
                    prompt = ("Relacione a conduta alegada nos documentos à pena prevista na Constituição, "
                              "se houver suporte. Diferencie a denúncia de um crime comprovado. "
                              "Se a Constituição não informar a duração da pena, diga isso sem inventar anos. "
                              + prompt)
                elif intent:
                    prompt = "Explique o que aconteceu neste caso e analise apenas as fontes disponíveis. " + prompt
                claims = verified_claims(hosted_claims(prompt, evidence,
                    EgressPolicy(confidential=confidential,
                                 approved=os.environ.get("NOMOS_HOSTED_EGRESS_APPROVED") == "true")), evidence)
                if intent and not contextual_claims_supported(intent, evidence, claims):
                    claims = []
                generator_status = "validated" if claims else "no_supported_claims"
            except RuntimeError:
                generator_status = "unconfigured"
            except Exception:
                generator_status = "unavailable"
    if generator_status == "no_supported_claims":
        nearest_topics = list(dict.fromkeys(item.label for item in found[:3]))
        evidence = []
    citations = [_citation(item) for item in evidence]
    citation_by_chunk = {item["chunk_id"]: item["id"] for item in citations}
    safe_claims = []
    for item in claims:
        references = item.get("references") or [{"evidence_id": item["evidence_id"],
                                                  "quote": item["text"]}]
        supports = [{"citation_id": citation_by_chunk[reference["evidence_id"]],
                     "quote": reference["quote"]} for reference in references]
        safe_claims.append({"text": item["text"], "kind": item.get("kind", "quote"),
                            "citation_id": supports[0]["citation_id"],
                            "citation_ids": [support["citation_id"] for support in supports],
                            "supports": supports})
    status = response_status(safe_claims, evidence, generator_status)
    message_id = uuid4()
    result = {"id": str(message_id), "status": status, "scope": payload.scope,
              "mode": payload.mode, "nearest_topics": nearest_topics,
              "claims": safe_claims, "citations": citations, "retrieval": meta,
              "generator_status": generator_status, "confidential": confidential,
              "notice": "A vigência em data específica não foi validada para o texto consolidado."}
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        conn.execute(text("""INSERT INTO chat_message(id,case_id,actor_id,mode,status,
            question_ciphertext,response_ciphertext) VALUES(:id,:case,:actor,:mode,:status,:question,:response)"""),
            {"id": message_id, "case": case_id, "actor": context.user_id, "status": status,
             "mode": payload.mode,
             "question": encrypt(payload.question.encode(), str(message_id).encode()),
             "response": encrypt(json.dumps({k: v for k, v in result.items() if k != "citations"}).encode(),
                                 str(message_id).encode())})
        for citation in citations:
            conn.execute(text("""INSERT INTO chat_citation(id,case_id,message_id,source_type,citation_ciphertext)
                VALUES(:id,:case,:message,:type,:cipher)"""),
                {"id": UUID(citation["id"]), "case": case_id, "message": message_id,
                 "type": citation["source_type"],
                 "cipher": encrypt(json.dumps(citation).encode(), citation["id"].encode())})
        audit(conn, context, case_id, "chat.ask")
    return result


@router.post("")
def ask(case_id: UUID, payload: Ask, context: RequestContext = Depends(current_context)) -> dict:
    return _ask(case_id, payload, context)


@router.post("/stream")
def ask_stream(case_id: UUID, payload: Ask, context: RequestContext = Depends(current_context)):
    def events():
        yield "event: progress\ndata: {\"phase\":\"retrieving\"}\n\n"
        try:
            result = _ask(case_id, payload, context)
            yield "event: result\ndata: " + json.dumps(result, ensure_ascii=False) + "\n\n"
        except HTTPException as error:
            yield "event: error\ndata: " + json.dumps({"detail": error.detail}) + "\n\n"
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@router.get("")
def history(case_id: UUID, context: RequestContext = Depends(current_context)) -> list[dict]:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        rows = conn.execute(text("""SELECT id,question_ciphertext,response_ciphertext,created_at
            FROM chat_message WHERE case_id=:case ORDER BY created_at DESC LIMIT 50"""),
            {"case": case_id}).mappings().all()
        results = []
        for row in rows:
            citations = conn.execute(text("SELECT id,citation_ciphertext FROM chat_citation WHERE message_id=:id"),
                                     {"id": row.id}).mappings().all()
            response = json.loads(decrypt(row.response_ciphertext, str(row.id).encode()))
            response["citations"] = [_stored_citation(item) for item in citations]
            _without_stored_headers(response.get("claims", []), response["citations"])
            results.append({"question": decrypt(row.question_ciphertext, str(row.id).encode()).decode(),
                            "created_at": row.created_at, **response})
        audit(conn, context, case_id, "chat.history")
        return results


@router.get("/citations/{citation_id}")
def citation_target(case_id: UUID, citation_id: UUID,
                    context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        row = conn.execute(text("""SELECT id,citation_ciphertext FROM chat_citation
            WHERE id=:id AND case_id=:case"""), {"id": citation_id, "case": case_id}).one_or_none()
        if row is None:
            raise HTTPException(404, "Citation not found")
        result = _stored_citation(row)
        audit(conn, context, case_id, "chat.citation")
        return result


@router.post("/{message_id}/feedback", status_code=201)
def feedback(case_id: UUID, message_id: UUID, payload: Feedback,
             context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        status = conn.execute(text("SELECT status FROM chat_message WHERE id=:id AND case_id=:case"),
                              {"id": message_id, "case": case_id}).scalar_one_or_none()
        if status is None:
            raise HTTPException(404, "Message not found")
        conn.execute(text("""INSERT INTO chat_feedback(id,case_id,message_id,actor_id,vote,message_status)
            VALUES(:id,:case,:message,:actor,:vote,:status)
            ON CONFLICT(message_id,actor_id) DO NOTHING"""),
            {"id": uuid4(), "case": case_id, "message": message_id, "actor": context.user_id,
             "vote": payload.vote, "status": status})
        audit(conn, context, case_id, "chat.feedback")
    return {"status": "recorded"}
