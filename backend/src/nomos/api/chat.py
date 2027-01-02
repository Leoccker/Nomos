"""Case-scoped conversation, immutable evidence targets and safe progress events."""

from datetime import date
import json
import logging
import os
import re
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from nomos.api.chat_context import (NO_HISTORY_NOTICE, CaseContext, chunk_for, load_documents, load_history, load_laws,
                                    stored_citation)
from nomos.ingestion.norms import article_label, norms, transition_rule
from nomos.retrieval.answer import (EgressPolicy, hosted_answer, missing_paragraphs, paragraph_claims, paragraphs, response_status,
                                    verified_claims)
from nomos.retrieval.evidence_menu import UNTRUSTED_INSTRUCTION
from nomos.retrieval.hybrid import Candidate, retrieve
from nomos.retrieval.models import without_context_header
from nomos.retrieval.public_candidates import FIRST_DAY, cancelled_sumulas, transition_rules
from nomos.retrieval.query import article_reference, old_wording_day, past_dates, sumula_mentions
from nomos.security.auth import current_context
from nomos.security.context import RequestContext, audit, require_case, transaction
from nomos.security.crypto import decrypt, encrypt
from nomos.security.delete import CHAT_GONE, delete_chat

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/cases/{case_id}/chat", tags=["chat"])
SCOPE_TYPES = {"all": {"legislation", "case_document"}, "public": {"legislation"}, "case": {"case_document"}}
HISTORY_TURNS = 10
TITLE_LENGTH = 120
TRIMMED_NOTICE = ("O caso excede o limite enviado ao modelo: só parte das páginas dos documentos está aqui, "
                  "escolhidas pela relevância para a pergunta. Não conclua que algo está ausente dos documentos; "
                  "diga que pode estar em páginas não enviadas.")


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    scope: str = Field(default="all", pattern="^(all|public|case)$")
    mode: str = Field(default="pergunta", pattern="^(pergunta|situacao)$")
    thinking: str | None = Field(default=None, pattern="^(low|medium|high)$")
    chat_id: UUID | None = None  # none: the answer starts a new chat
    as_of: date | None = None  # none: the law of today

    @field_validator("as_of")
    @classmethod
    def after_the_constitution(cls, value: date | None) -> date | None:
        if value and value < FIRST_DAY:
            raise ValueError("as_of must not be before 1988-10-05")
        return None if value == date.today() else value


class Feedback(BaseModel):
    vote: str = Field(pattern="^(useful|not_useful)$")


def _require_chat(conn, case_id: UUID, chat_id: UUID | None) -> None:
    if chat_id and conn.execute(text("SELECT id FROM chat WHERE id=:chat AND case_id=:case"),
                                {"chat": chat_id, "case": case_id}).scalar_one_or_none() is None:
        raise HTTPException(404, CHAT_GONE)


def _spend_question(conn) -> None:
    spent = conn.execute(text("SELECT plan_name,period,quota FROM spend_question()")).one_or_none()
    if spent:
        period, renewal = (("deste mês", "no dia 1º") if spent.period == "month" else ("de hoje", "amanhã"))
        raise HTTPException(429, f"Você já usou as {spent.quota} perguntas {period} do plano {spent.plan_name}. "
                                 f"A cota volta {renewal}.")


def _citation(item: Candidate) -> dict:
    return {"id": str(uuid4()), "chunk_id": item.id, "source_type": item.source_type,
            "source_version_id": item.source_version_id, "content_sha256": item.content_sha256,
            "excerpt": item.citable_text(), "quoted_text": item.citable_text(), "label": item.label, "norm": item.norm,
            "article_ref": item.article_ref, "urn": item.urn, "source_url": item.source_url,
            "document_id": item.document_id, "document_version_id": item.document_version_id,
            "page_no": item.page_no, "valid_from": item.valid_from and item.valid_from.isoformat(),
            "valid_to": item.valid_to and item.valid_to.isoformat(), "fonte_alteracao": item.fonte_alteracao,
            "temporal_status": "versao_do_documento" if item.source_type != "legislation"
            else "vigente_na_data" if item.valid_from else "texto_consolidado_sem_validacao_de_vigencia"}


def _notice(as_of: date | None, written: dict[str, tuple[date, date]]) -> str:
    if as_of is None:
        return "A vigência em data específica não foi validada para o texto consolidado."
    notice = [f"Consulta à lei vigente em {as_of:%d/%m/%Y}{f', porque a pergunta cita {next(iter(written))}' if written else ''}."]
    if as_of > date.today():
        notice.append("Mudanças ainda não publicadas não são conhecidas.")
    return " ".join(notice)


def _asked_date(dates: list[str]) -> str:
    return "" if not dates else f"de {dates[0]}" if len(dates) == 1 else "das datas citadas na pergunta"


def _other_date(question: str, as_of: date) -> str | None:
    """The date whose law the question asks for, when the field chose another one, which wins."""
    asked = old_wording_day(question) and next(iter(past_dates(question).items()))
    return asked[0] if asked and not asked[1][0] <= as_of <= asked[1][1] else None


def _wording_warning(citations: list[dict], written: dict[str, tuple[date, date]], as_of: date | None,
                     ignored: str | None = None) -> str | None:
    """Shown above the answer, whatever the model wrote: which date the laws quoted are of, when it may not be the one meant.

    written: the past dates in the question, empty when the date was chosen in the field, which as_of then holds.
    ignored: the date in the question that gave way to the one in the field.
    """
    if not written and as_of is None:
        return None
    laws = [(norm.label, item["valid_from"]) for item in citations if item["source_type"] == "legislation"
            # An amendment's own transition rule is read together with the Constitution, which has its history.
            and not (norm := norms()[item["norm"]]).transition]
    asked = _asked_date(list(written) or [f"{as_of:%d/%m/%Y}"])
    notes = []
    if ignored:
        notes.append(f"A pergunta cita {ignored}, mas foi usada a lei vigente em {as_of:%d/%m/%Y}, a data do campo “Lei vigente em”.")
    if written and as_of:
        if not citations or any(since for _, since in laws):
            notes.append(f"Foi usada a lei vigente em {as_of:%d/%m/%Y}, porque a pergunta cita {next(iter(written))}. "
                         "Para outra data, preencha “Lei vigente em”.")
    # No earlier Constitution is here, whatever the date in the field: there is nothing to suggest.
    early = any(last < FIRST_DAY for _, last in written.values())
    if not as_of and not early and (newer := sorted({label for label, since in laws if since and any(
            since > first.isoformat() for first, _ in written.values())})):
        notes.append(f"O texto mostrado ({', '.join(newer)}) é o atual, e não o {asked}. "
                     "Para ver a redação de uma data, preencha “Lei vigente em”.")
    if current := sorted({label for label, since in laws if early or not since}):
        notes.append(f"O Nomos não tem a redação {asked} ({', '.join(current)}). "
                     "O texto mostrado é o atual, que pode ser diferente.")
    return " ".join(notes) or None


def _absence(conn, question: str, as_of: date) -> str:
    """Why an article asked by number has no wording on the date: that is an answer, not a lack of basis."""
    reference = article_reference(question)
    if reference is None or reference[1] is None:
        return ""
    ref, norm = reference
    rows = conn.execute(text("""SELECT pv.legal_status,pv.valid_from FROM provision p JOIN norm n ON n.id=p.norm_id
        JOIN norm_snapshot ns ON ns.norm_id=n.id AND ns.active
        JOIN provision_version pv ON pv.provision_id=p.id AND pv.snapshot_id=ns.id
        WHERE n.urn=:urn AND p.article_ref=:ref AND (pv.valid_from IS NULL OR pv.valid_to IS NULL OR pv.valid_to>:as_of)
        ORDER BY pv.valid_from LIMIT 1"""), {"urn": norms()[norm].urn, "ref": ref, "as_of": as_of}).mappings().all()
    if not rows or rows[0]["valid_from"] is None:
        return ""
    label = article_label(norms()[norm], ref)
    if rows[0]["valid_from"] > as_of:
        return f" {label}: o artigo ainda não existia nessa data."
    return {"revogado": f" {label}: o artigo estava revogado nessa data.",
            "sem_vigencia": f" {label}: a redação dessa data não pôde ser confirmada."}.get(rows[0]["legal_status"], "")


def _without_stored_headers(claims: list[dict], citations: list[dict]) -> None:
    labels = {item["id"]: item["label"] for item in citations if item["source_type"] == "legislation"}
    for claim in claims:
        for support in claim.get("supports") or []:
            if support.get("citation_id") in labels:
                support["quote"] = without_context_header(support["quote"], labels[support["citation_id"]])


def _retrieve(*args, **kwargs) -> tuple[list[Candidate], dict]:
    try:
        return retrieve(*args, **kwargs)
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error
    except (httpx.HTTPError, ValueError) as error:
        raise HTTPException(503, "Local retrieval is temporarily unavailable") from error


def _excerpts(prefix: str, items: list[Candidate], context: CaseContext) -> list[dict]:
    listed = []
    for number, item in enumerate(items, 1):
        key = f"{prefix}-{number}"
        context.sources[key] = Candidate(id=key, source_type=item.source_type, source_version_id=item.source_version_id,
                                         content_sha256=item.content_sha256, text=item.citable_text(), label=item.label,
                                         urn=item.urn, norm=item.norm, article_ref=item.article_ref,
                                         valid_from=item.valid_from, valid_to=item.valid_to)
        context.frozen[key] = _citation(item)
        listed.append({"id": key, "rotulo": item.label, "texto": item.citable_text(),
                       **({"aviso": NO_HISTORY_NOTICE} if context.as_of and item.valid_from is None else {})})
    return listed


def _add_transitions(conn, built: CaseContext, items: list[Candidate]) -> None:
    # Only the changed articles go in: a rule already saved, found or cited before still has to come with the date.
    if rules := transition_rules(conn, [item for item in items
                                        if transition_rule(item.norm, item.article_ref, built.as_of)], built.as_of):
        # The rule counts its stages from the publication date, which only the amendment's name carries.
        built.payload["regras_de_transicao"] = [{**excerpt, "norma": norms()[rule.norm].name} for excerpt, rule
                                                in zip(_excerpts("transicao", rules, built), rules, strict=True)]
        built.payload["hoje"] = (built.as_of or date.today()).isoformat()


def _overlap(quote: str, passage: str, source: str) -> bool:
    start, changed = source.find(quote), source.find(passage)
    return quote in passage or min(start, changed) >= 0 and start < changed + len(passage) and changed < start + len(quote)


def _with_transition_notice(claims: list[dict], built: CaseContext) -> list[dict]:
    """After the first paragraph quoting a passage in transition, the rule in force, unless the answer states it."""
    for listed in built.payload.get("regras_de_transicao", []):
        rule = built.sources[listed["id"]]
        spec = norms()[rule.norm].transition
        cited = [(index, built.sources[reference["evidence_id"]], reference["quote"])
                 for index, claim in enumerate(claims) for reference in claim["references"]]
        if any((item.norm, item.article_ref) == (rule.norm, rule.article_ref)
               and re.search(rf"\b{spec['in_force']}\b", claims[index]["text"]) for index, item, _ in cited):
            continue
        after = next((index + 1 for index, item, quote in cited
                      if (item.norm, item.article_ref) == (spec["norm"], spec["article_ref"])
                      and _overlap(quote, spec["passage"], item.text)), None)
        if after is not None:
            claims = [*claims[:after], {"text": spec["notice"], "kind": "law",
                                        "references": [{"evidence_id": rule.id, "quote": rule.text}]}, *claims[after:]]
    return claims


def _add_cancelled(conn, built: CaseContext, named_in: str) -> list[Candidate]:
    cancelled = cancelled_sumulas(conn, named_in)
    if cancelled:
        built.sources.update({item.id: item for item in cancelled})
        built.payload["sumulas_canceladas"] = [{"id": item.id, "rotulo": item.label, "texto": item.text}
                                               for item in cancelled]
    return cancelled


def _named_with_court(items: list[Candidate], question: str) -> list[Candidate]:
    """Without the court, "Súmula 603" may be another one: only the model, which reads the whole question, can tell."""
    return [item for item in items if (item.article_ref, item.norm) in sumula_mentions(question)]


def _with_cancelled_notice(claims: list[dict], cancelled: list[Candidate], built: CaseContext) -> list[dict]:
    """First, that the súmula asked about is no longer in force, unless the answer states it."""
    notices = []
    for item in cancelled:
        if any(re.search(r"(?i)\b(?:cancel|supera|revog)", claim["text"]) for claim in claims for reference in claim["references"]
               if (cited := built.sources[reference["evidence_id"]]).norm == item.norm and cited.article_ref == item.article_ref):
            continue
        # The text opens with "Súmula 603 (cancelada)"; the STJ's ends with who cancelled it and when, the STF's does not.
        title, *_, last = item.text.split("\n")
        decision = last if re.search("CANCEL|REVOG", last) else ""
        norm = norms()[item.norm]
        status = title.rpartition("(")[2].rstrip(")")
        notices.append({"text": f"A {norm.unit} {item.article_ref} do {norm.label} foi {status} e não vale mais. {decision}".strip(),
                        "kind": "law", "references": [{"evidence_id": item.id, "quote": decision or title}]})
    return notices + claims


def _tokens(value) -> int:
    # shortcut: about 4 characters per token for Portuguese JSON; switch to the provider's token count if it drifts.
    return len(json.dumps(value, ensure_ascii=False)) // 4


def _fit(context: RequestContext, case_id: UUID, question: str, built: CaseContext,
         documents: list, budget: int) -> int:
    """Trim an oversized case to the budget; returns how many pages were kept.

    Laws and notes always go. The oldest history goes first, then document pages are added
    best-ranked first (case search), the rest in document order, until the budget is spent.
    """
    payload = built.payload
    payload["documentos"] = [{"id": item.id, "nome": item.name, "total_paginas": len(item.pages), "paginas": []}
                             for item in documents]
    payload["aviso_contexto"] = TRIMMED_NOTICE
    while payload["historico"] and _tokens(payload) > budget:
        payload["historico"].pop(0)
    try:
        found, _ = _retrieve(context, case_id, question, "case", limit=40)
    except HTTPException:
        found = []  # no ranking: pages go in document order
    position = {item.version_id: index for index, item in enumerate(documents)}
    ranked = [(position[item.document_version_id], item.page_no) for item in found
              if item.document_version_id in position]
    natural = [(index, page["pagina"]) for index, item in enumerate(documents) for page in item.pages]
    pages = {(index, page["pagina"]): page for index, item in enumerate(documents) for page in item.pages}
    remaining, kept = budget - _tokens(payload), set()
    for key in dict.fromkeys(ranked + natural):
        page = pages.get(key)
        if page is None:
            continue
        cost = _tokens(page) + 1
        if cost > remaining:
            if remaining < 1000:
                continue
            # A page larger than what is left still lends its beginning; any quote from it stays literal.
            page = {**page, "texto": page["texto"][:remaining * 4 - 200], "cortada": True}
            cost = remaining
        kept.add(key)
        remaining -= cost
    for index, item in enumerate(documents):
        payload["documentos"][index]["paginas"] = [page for page in item.pages if (index, page["pagina"]) in kept]
    return len(kept)


def _case_context(conn, context: RequestContext, case_id: UUID, scope: str, question: str,
                  chat_id: UUID | None, as_of: date | None = None) -> tuple[CaseContext, dict]:
    """Documents, saved laws and the chat's recent history; whole when they fit NOMOS_CONTEXT_TOKENS, else trimmed.

    The budget covers the case; a search round later adds up to ten short law excerpts on top.
    """
    types = SCOPE_TYPES[scope]
    built = CaseContext(payload={}, as_of=as_of)
    if as_of:
        built.payload["data_de_referencia"] = as_of.isoformat()
    documents = load_documents(conn, case_id) if "case_document" in types else []
    laws = load_laws(conn, case_id, as_of) if "legislation" in types else []
    built.payload["documentos"] = [{"id": item.id, "nome": item.name, "paginas": item.pages} for item in documents]
    built.payload["leis_salvas"] = [{"id": law.id, "rotulo": law.label, "texto": law.text,
                                     **({"aviso": notice} if notice else {})} for law, notice, _ in laws]
    built.payload["notas_do_advogado_nao_citaveis"] = [{"lei": law.id, "rotulo": law.label, "nota": note}
                                                       for law, _, note in laws if note]
    built.documents = {item.id: item for item in documents}
    built.sources.update({item.id: item.source for item in documents})
    built.sources.update({law.id: law for law, _, _ in laws if law.text})
    history = load_history(conn, case_id, chat_id, types, limit=HISTORY_TURNS) if chat_id else []
    for _, prior in history:
        for key, citation in prior.items():
            valid_from, valid_to = (value and date.fromisoformat(value)
                                    for value in (citation.get("valid_from"), citation.get("valid_to")))
            source = Candidate(id=key, source_type=citation["source_type"],
                               source_version_id=str(citation["source_version_id"]),
                               content_sha256=citation["content_sha256"],
                               text=citation["quoted_text"], label=citation["label"],
                               urn=citation.get("urn"), norm=citation.get("norm"),
                               article_ref=citation.get("article_ref"),
                               valid_from=valid_from, valid_to=valid_to)
            # Still told in the history, but a wording of another date (or of no known date) is not quoted again.
            if source.source_type == "case_document" or source.valid_on(as_of or date.today()) and (valid_from or not as_of):
                built.frozen[key], built.sources[key] = citation, source
    built.payload["historico"] = [{**item, "citacoes": [cited for cited in item["citacoes"] if cited["id"] in built.sources]}
                                  for item, _ in reversed(history)]
    pages_total = sum(len(item.pages) for item in documents)
    meta = {"document_count": len(documents), "law_count": len(laws), "history_messages": len(history),
            "pages_total": pages_total, "pages_sent": pages_total, "trimmed": False}
    budget = int(os.environ.get("NOMOS_CONTEXT_TOKENS", "100000"))
    if _tokens(built.payload) > budget:
        meta.update(trimmed=True, pages_sent=_fit(context, case_id, question, built, documents, budget),
                    history_messages=len(built.payload["historico"]))
    meta["estimated_tokens"] = _tokens(built.payload)
    return built, meta


def _resolve(conn, case_id: UUID, built: CaseContext, source_id: str, quote: str) -> tuple[str, dict] | None:
    """A verified quote becomes a frozen citation pointing at the exact chunk/version it came from."""
    if source_id in built.documents:
        document = built.documents[source_id]
        chunk = chunk_for(conn, case_id, document.version_id, quote)
        if chunk is None:
            return None
        return str(chunk.id), _citation(Candidate(
            id=str(chunk.id), source_type="case_document", source_version_id=document.version_id,
            content_sha256=chunk.content_sha256, text=chunk.text, label=f"{document.name}, p. {chunk.page_no}",
            document_id=document.source.document_id, document_version_id=document.version_id, page_no=chunk.page_no))
    if source_id in built.frozen:
        return source_id, {**built.frozen[source_id], "id": str(uuid4())}
    law = built.sources.get(source_id)
    if law is None:
        return None
    # Saved laws and cancelled súmulas have no retrieval chunk; source_version_id and content_sha256 freeze the article text.
    return source_id, {**_citation(law), "chunk_id": None}


def _contextual(conn, context: RequestContext, case_id: UUID, scope: str, question: str,
                thinking: str | None = None, chat_id: UUID | None = None, as_of: date | None = None) -> tuple:
    policy = EgressPolicy(confidential=False, approved=True)
    built, context_meta = _case_context(conn, context, case_id, scope, question, chat_id, as_of)
    allow_search = "legislation" in SCOPE_TYPES[scope]
    if allow_search and (dates := past_dates(question)):
        asked = _asked_date(list(dates))
        if not as_of:
            built.payload["aviso_data"] = (
                f"Os textos de lei deste contexto são os atuais, e não os {asked}. Responda com o texto atual, sem afirmar o que "
                "valia na época nem comentar a falta da redação antiga: a tela já explica isso. Só escreva essa data se citar "
                "um documento que a traga.")
        elif same := next((label for label, (first, last) in dates.items() if first <= as_of <= last), None):
            built.payload["aviso_data"] = f"Para se referir à data da consulta, escreva \"em {same}\", como na pergunta."
        elif _other_date(question, as_of):
            built.payload["aviso_data"] = (
                f"O usuário escolheu a lei de {as_of:%d/%m/%Y}, embora a pergunta cite outra data. Responda só pela lei de "
                f"{as_of:%d/%m/%Y}, dizendo essa data, e não escreva a data da pergunta nem a comente: a tela já explica isso.")
    laws = [item for item in built.sources.values() if item.source_type == "legislation"]
    _add_transitions(conn, built, laws)
    cancelled = _add_cancelled(conn, built, question) if allow_search else []
    _require_chat(conn, case_id, chat_id)  # deleted since the history was read: do not send it
    reply = hosted_answer(question, built.payload, policy, allow_search=allow_search, thinking=thinking)
    queries: list[str] = []
    found: list[Candidate] = []
    if allow_search and reply.get("action") == "search":
        queries = [item.strip() for item in reply.get("queries") or [] if isinstance(item, str) and item.strip()][:3]
        merged: dict[str, Candidate] = {}
        for query in queries:
            for item in _retrieve(context, case_id, query, "public", as_of=as_of)[0]:
                if item.id not in merged or item.score > merged[item.id].score:
                    merged[item.id] = item
        found = sorted(merged.values(), key=lambda item: -item.score)[:10]
        built.payload["resultados_busca"] = _excerpts("busca", found, built)
        _add_transitions(conn, built, laws + found)
        # A súmula may be named only in a document or earlier in the chat: the model then asks for it by number.
        _add_cancelled(conn, built, "; ".join([question, *queries]))
        _require_chat(conn, case_id, chat_id)
        reply = hosted_answer(question, built.payload, policy, allow_search=False, thinking=thinking)
    problems: list[str] = []
    marked = paragraph_claims(reply, built.sources)
    claims = verified_claims(marked, list(built.sources.values()), problems, as_of)
    repaired = False
    dropped = str(reply.get("resposta") or "")
    missing = missing_paragraphs(reply, claims)
    if (missing or not claims and reply.get("action") == "answer" and dropped.strip()) and not UNTRUSTED_INSTRUCTION.search(dropped):
        # One repair call when a paragraph was dropped, since the others may depend on it: the model sees its answer and
        # why, never a new search. An answer carrying an injected instruction is not sent back for a second try.
        known = {claim["text"] for claim in marked}
        problems += [f"parágrafo \"{item[:80]}…\": sem marcador [n] de uma citação" for item in missing if item not in known]
        built.payload["revisao"] = {"resposta_descartada": reply.get("resposta"), "citacoes": reply.get("citacoes"),
                                    "problemas": problems[:6] or ["nenhum parágrafo tem marcador [n] de uma citação"]}
        _require_chat(conn, case_id, chat_id)
        try:
            second = hosted_answer(question, built.payload, policy, allow_search=False, thinking=thinking)
        except Exception as error:
            if not claims:
                raise
            logger.warning("repair unavailable, keeping the verified part: %s", type(error).__name__)
        else:
            marked_again = paragraph_claims(second, built.sources)
            better = verified_claims(marked_again, list(built.sources.values()), as_of=as_of)
            # A second answer with fewer paragraphs lost one for good, even if all it says was verified.
            still = missing_paragraphs(second, better) or missing[:max(0, len(claims) + len(missing) - len(better))]
            if not claims or better and len(still) < len(missing):
                reply, marked, claims, missing = second, marked_again, better, still
            repaired = True
    citations: dict[str, dict] = {}
    safe_claims = []
    claims = _with_cancelled_notice(_with_transition_notice(claims, built), _named_with_court(cancelled, question), built)
    for claim in claims:
        resolved = [_resolve(conn, case_id, built, reference["evidence_id"], reference["quote"])
                    for reference in claim["references"]]
        if None in resolved:
            missing.append(claim["text"])
            continue
        supports = []
        for (key, citation), reference in zip(resolved, claim["references"]):
            citations.setdefault(key, citation)
            supports.append({"citation_id": citations[key]["id"], "quote": reference["quote"]})
        if supports:
            safe_claims.append({"text": claim["text"], "kind": claim["kind"],
                                "citation_id": supports[0]["citation_id"],
                                "citation_ids": list(dict.fromkeys(support["citation_id"] for support in supports)),
                                "supports": supports})
    meta = {"counts": {"case_document": context_meta["document_count"],
                       "legislation": context_meta["law_count"] + len(found)},
            "retrieval_policy": "case-context", "context": context_meta, "search_queries": queries,
            "repaired": repaired, "incomplete": bool(safe_claims and missing)}
    nearest_topics = [] if safe_claims else list(dict.fromkeys(item.label for item in found[:3]))
    if not safe_claims:
        # Counts only, never case text: shows which stage dropped every paragraph.
        written = [line for line in paragraphs(str(reply.get("resposta") or "")) if line.strip()]
        logger.warning("no supported claims: action=%s paragraphs=%d with_markers=%d verified=%d docs=%d laws=%d "
                       "tokens=%s trimmed=%s repaired=%s", reply.get("action"), len(written), len(marked),
                       len(claims), context_meta["document_count"], context_meta["law_count"],
                       context_meta.get("estimated_tokens"), context_meta["trimmed"], repaired)
    return (safe_claims, list(citations.values()), meta, nearest_topics,
            "validated" if safe_claims else "no_supported_claims")


def _ask(case_id: UUID, payload: Ask, context: RequestContext) -> dict:
    question = payload.question.strip()
    prompt = ("Identifique os dispositivos aplicáveis aos fatos descritos: " + question
              if payload.mode == "situacao" else question)
    # The date in the field wins; without it, one written in a question about the law of that time. A described
    # situation only dates its facts.
    written = past_dates(question) if payload.as_of is None and payload.scope != "case" else {}
    as_of = payload.as_of or (old_wording_day(question) if written and payload.mode == "pergunta" else None)
    if as_of and as_of < FIRST_DAY:
        as_of = None
    generated = None
    generator_error = None
    # Committed before the long transaction below: the question counts even if the answer fails later, since the
    # model may have been paid, and a burst does not hold every pooled connection while waiting to count.
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        _require_chat(conn, case_id, payload.chat_id)
        _spend_question(conn)
    # Hold the case row through hosted generation. A concurrent confidentiality update
    # must commit before this read or wait until the external call has finished.
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        confidential_row = conn.execute(text(
            "SELECT is_confidential FROM legal_case WHERE id=:id FOR SHARE"), {"id": case_id}).scalar_one_or_none()
        if confidential_row is None:
            raise HTTPException(404, "Case not found")
        _require_chat(conn, case_id, payload.chat_id)
        confidential = bool(confidential_row)
        generator_status = "local_only" if confidential else "unconfigured"
        # Confidential cases never build or send the case context.
        if not confidential and os.environ.get("NOMOS_HOSTED_EGRESS_APPROVED") == "true":
            try:
                generated = _contextual(conn, context, case_id, payload.scope, prompt, payload.thinking,
                                        payload.chat_id, as_of)
            except HTTPException:
                raise
            except RuntimeError:
                generator_status = "unconfigured"
            except Exception as error:
                generator_error = getattr(getattr(error, "response", None), "status_code", None)
                # Only the error class and status reach the log, never case content.
                logger.warning("hosted generation unavailable: %s %s", type(error).__name__, generator_error)
                generator_status = "unavailable"
    if generated is not None:
        safe_claims, citations, meta, nearest_topics, generator_status = generated
    else:
        # Local path: retrieved excerpts only, behind the sufficiency gate.
        found, meta = _retrieve(context, case_id, question, payload.scope, as_of=as_of)
        supported = bool(found) and meta["sufficient"]
        safe_claims = []
        with transaction(context=context, case_id=case_id) as conn:
            shown = [item for item in found[:5] if item.source_type in meta.get("approved_sources", SCOPE_TYPES["all"])]
            citations = [_citation(item) for item in shown + transition_rules(conn, shown, as_of)] if supported else []
            if payload.scope != "case":
                citations = [{**_citation(item), "chunk_id": None}
                             for item in _named_with_court(cancelled_sumulas(conn, question), question)] + citations
        nearest_topics = [] if citations else list(dict.fromkeys(item.label for item in found[:3]))
    status = response_status(safe_claims, citations, generator_status)
    notice = _notice(as_of, written)
    if as_of and payload.scope != "case" and status == "insufficient_basis":
        with transaction(context=context, case_id=case_id) as conn:
            notice += _absence(conn, question, as_of)
    shown = meta.get("context") or {}
    if shown.get("pages_sent", 0) < shown.get("pages_total", 0):
        notice = (f"Caso grande: foram enviadas {shown['pages_sent']} de {shown['pages_total']} páginas, "
                  f"escolhidas pela relevância para a pergunta. {notice}")
    message_id, chat_id = uuid4(), payload.chat_id or uuid4()
    result = {"id": str(message_id), "chat_id": str(chat_id), "status": status, "scope": payload.scope,
              "mode": payload.mode, "nearest_topics": nearest_topics,
              "claims": safe_claims, "citations": citations, "retrieval": meta,
              "generator_status": generator_status, "generator_error": generator_error,
              "confidential": confidential, "as_of": as_of and as_of.isoformat(),
              "notice": notice, "wording_warning": _wording_warning(
                  citations, written, as_of, payload.as_of and payload.scope != "case" and payload.mode == "pergunta"
                  and _other_date(question, as_of) or None)}
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id, "editor")
        # A chat deleted during generation stays deleted: the update finds no row, and holds the row otherwise.
        if payload.chat_id is None:
            conn.execute(text("INSERT INTO chat(id,case_id) VALUES(:chat,:case)"), {"chat": chat_id, "case": case_id})
        elif conn.execute(text("UPDATE chat SET updated_at=now() WHERE id=:chat AND case_id=:case RETURNING id"),
                          {"chat": chat_id, "case": case_id}).scalar_one_or_none() is None:
            raise HTTPException(404, CHAT_GONE)
        conn.execute(text("""INSERT INTO chat_message(id,case_id,chat_id,actor_id,mode,status,
            question_ciphertext,response_ciphertext)
            VALUES(:id,:case,:chat,:actor,:mode,:status,:question,:response)"""),
            {"id": message_id, "case": case_id, "chat": chat_id, "actor": context.user_id, "status": status,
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
def list_chats(case_id: UUID, context: RequestContext = Depends(current_context)) -> list[dict]:
    # shortcut: every chat of the case, and history() every message; paginate when a case nears a few hundred.
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        rows = conn.execute(text("""SELECT c.id,c.updated_at,m.id AS message_id,m.question_ciphertext
            FROM chat c JOIN LATERAL (SELECT id,question_ciphertext FROM chat_message
                WHERE chat_id=c.id ORDER BY created_at,id LIMIT 1) m ON true
            WHERE c.case_id=:case ORDER BY c.updated_at DESC,c.id"""), {"case": case_id}).mappings().all()
        audit(conn, context, case_id, "chat.list")
        # The first question names the chat, so no title is stored outside the ciphertext.
        questions = [decrypt(row.question_ciphertext, str(row.message_id).encode()).decode() for row in rows]
        return [{"id": row.id, "updated_at": row.updated_at,
                 "title": question if len(question) <= TITLE_LENGTH else question[:TITLE_LENGTH - 1] + "…"}
                for row, question in zip(rows, questions, strict=True)]


@router.get("/{chat_id}")
def history(case_id: UUID, chat_id: UUID, context: RequestContext = Depends(current_context)) -> list[dict]:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        _require_chat(conn, case_id, chat_id)
        rows = conn.execute(text("""SELECT id,question_ciphertext,response_ciphertext,created_at
            FROM chat_message WHERE case_id=:case AND chat_id=:chat ORDER BY created_at DESC,id DESC"""),
            {"case": case_id, "chat": chat_id}).mappings().all()
        cited: dict[UUID, list] = {row.id: [] for row in rows}
        for item in conn.execute(text("""SELECT id,message_id,citation_ciphertext FROM chat_citation
            WHERE message_id = ANY(:ids)"""), {"ids": list(cited)}).mappings():
            cited[item.message_id].append(item)
        results = []
        for row in rows:
            response = json.loads(decrypt(row.response_ciphertext, str(row.id).encode()))
            response["citations"] = [stored_citation(item) for item in cited[row.id]]
            _without_stored_headers(response.get("claims", []), response["citations"])
            results.append({"question": decrypt(row.question_ciphertext, str(row.id).encode()).decode(),
                            "created_at": row.created_at, **response})
        audit(conn, context, case_id, "chat.history")
        return results


@router.delete("/{chat_id}", status_code=204)
def remove_chat(case_id: UUID, chat_id: UUID, context: RequestContext = Depends(current_context)) -> None:
    delete_chat(context, case_id, chat_id)


@router.get("/citations/{citation_id}")
def citation_target(case_id: UUID, citation_id: UUID,
                    context: RequestContext = Depends(current_context)) -> dict:
    with transaction(context=context, case_id=case_id) as conn:
        require_case(conn, case_id)
        row = conn.execute(text("""SELECT id,citation_ciphertext FROM chat_citation
            WHERE id=:id AND case_id=:case"""), {"id": citation_id, "case": case_id}).one_or_none()
        if row is None:
            raise HTTPException(404, "Citation not found")
        result = stored_citation(row)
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
