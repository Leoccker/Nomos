"""Whole-case context for hosted generation: documents, saved laws, lawyer notes and chat history.

Every query runs on the caller's RLS transaction and also filters by case id.
"""

from dataclasses import dataclass, field, replace
from datetime import date
import json
from uuid import UUID

from sqlalchemy import text

from nomos.api.laws import _note_context
from nomos.ingestion.norms import article_label, norm_of
from nomos.retrieval.models import Candidate, without_context_header
from nomos.security.crypto import decrypt

NO_HISTORY_NOTICE = "Redação histórica indisponível: este é o texto atual."


def stored_citation(row) -> dict:
    citation = json.loads(decrypt(row.citation_ciphertext, str(row.id).encode()))
    # Citations saved before citable_text() still carry the legislation context header.
    if citation["source_type"] == "legislation":
        for key in ("excerpt", "quoted_text"):
            citation[key] = without_context_header(citation[key], citation["label"])
    return citation


@dataclass
class Document:
    id: str
    name: str
    version_id: str
    pages: list[dict]
    source: Candidate


@dataclass
class CaseContext:
    payload: dict
    as_of: date | None = None  # none: today
    sources: dict[str, Candidate] = field(default_factory=dict)
    documents: dict[str, Document] = field(default_factory=dict)
    frozen: dict[str, dict] = field(default_factory=dict)  # ready citation per history/search source id


def _pages(full: str, sizes: list[tuple[int, int]]) -> list[dict]:
    # The worker joins page texts with a blank line; document_page keeps each page's length.
    pages, start = [], 0
    for page_no, size in sizes:
        pages.append({"pagina": page_no, "texto": full[start:start + size]})
        start += size + 2
    if not pages or start - 2 != len(full):
        return [{"pagina": None, "texto": full}]
    return [page for page in pages if page["texto"].strip()]


def load_documents(conn, case_id: UUID) -> list[Document]:
    rows = conn.execute(text("""SELECT d.id,d.name,v.id AS version_id,v.extracted_ciphertext
        FROM document d JOIN document_version v ON v.id=d.current_version_id AND v.case_id=d.case_id
        WHERE d.case_id=:case AND v.processing_status IN ('ready','partial') AND v.extracted_ciphertext IS NOT NULL
        ORDER BY d.created_at,d.id"""), {"case": case_id}).mappings().all()
    documents = []
    for row in rows:
        full = decrypt(row.extracted_ciphertext, str(row.version_id).encode()).decode()
        sizes = conn.execute(text("""SELECT page_no,char_count FROM document_page
            WHERE case_id=:case AND version_id=:version ORDER BY page_no"""),
            {"case": case_id, "version": row.version_id}).all()
        key = f"doc-{row.id}"
        documents.append(Document(key, row.name, str(row.version_id), _pages(full, [tuple(item) for item in sizes]),
                                  Candidate(id=key, source_type="case_document", source_version_id=str(row.version_id),
                                            content_sha256="", text=full, label=row.name,
                                            document_id=str(row.id), document_version_id=str(row.version_id))))
    return documents


def load_laws(conn, case_id: UUID, as_of: date | None = None) -> list[tuple[Candidate, str, str]]:
    """Each saved law in the wording of the date, a notice for the model and the lawyer's note.

    Empty text: the article has no verified wording on the date, so nothing of it can be quoted.
    """
    rows = conn.execute(text("""
        SELECT cl.provision_id,cl.source_version_id,cl.content_sha256,cl.note_ciphertext,
            n.urn AS norm_urn,p.urn,p.article_ref,pv.text,
            snap.source_url,(cur.id IS NULL OR cur.content_sha256 <> cl.content_sha256) AS text_changed,
            pv.valid_from,pv.valid_to,pv.fonte_alteracao,cur.valid_from IS NOT NULL AS has_history,
            dated.id AS dated_id,dated.text AS dated_text,dated.content_sha256 AS dated_sha256,
            dated.valid_from AS dated_from,dated.valid_to AS dated_to,dated.fonte_alteracao AS dated_fonte
        FROM case_law cl JOIN provision p ON p.id=cl.provision_id
        JOIN provision_version pv ON pv.id=cl.source_version_id
        JOIN norm_snapshot snap ON snap.id=pv.snapshot_id
        JOIN norm n ON n.id=p.norm_id
        LEFT JOIN norm_snapshot ns ON ns.norm_id=p.norm_id AND ns.active
        LEFT JOIN provision_version cur ON cur.provision_id=p.id AND cur.snapshot_id=ns.id AND cur.valid_to IS NULL
        LEFT JOIN provision_version dated ON dated.provision_id=p.id AND dated.snapshot_id=ns.id
            AND dated.legal_status='vigente' AND daterange(dated.valid_from,dated.valid_to) @> CAST(:as_of AS date)
        WHERE cl.case_id=:case ORDER BY cl.created_at,cl.provision_id
    """), {"case": case_id, "as_of": as_of or date.today()}).mappings().all()
    laws = []
    for row in rows:
        norm = norm_of(row.norm_urn)
        label = article_label(norm, row.article_ref)
        note = (decrypt(row.note_ciphertext, _note_context(case_id, row.provision_id)).decode()
                if row.note_ciphertext else "")
        law = Candidate(id=f"lei-{row.provision_id}", source_type="legislation",
                        source_version_id=str(row.source_version_id), content_sha256=row.content_sha256,
                        text=row.text, label=label, urn=row.urn, norm=norm.key,
                        article_ref=row.article_ref, source_url=row.source_url,
                        valid_from=row.valid_from, valid_to=row.valid_to, fonte_alteracao=row.fonte_alteracao)
        notice = "Esta versão salva difere do texto do corpus atual." if row.text_changed else ""
        # Without a date the saved wording goes as it is, unless it is one that had already ended when it was saved.
        if row.has_history and (as_of or row.valid_to):
            if row.dated_id is None:
                law = replace(law, text="")
                notice = "O Nomos não tem redação vigente confirmada deste artigo na data consultada."
            else:
                notice = ("A redação vigente na data consultada difere da salva no caso."
                          if row.dated_sha256 != row.content_sha256 else "")
                law = replace(law, source_version_id=str(row.dated_id), content_sha256=row.dated_sha256,
                              text=row.dated_text, valid_from=row.dated_from, valid_to=row.dated_to,
                              fonte_alteracao=row.dated_fonte)
        elif as_of:
            notice = NO_HISTORY_NOTICE
        laws.append((law, notice, note))
    return laws


def load_history(conn, case_id: UUID, chat_id: UUID, source_types: set[str],
                 limit: int = 50) -> list[tuple[dict, dict[str, dict]]]:
    """One chat, newest first: what each answer said and the frozen excerpts it cited."""
    rows = conn.execute(text("""SELECT id,question_ciphertext,response_ciphertext FROM chat_message
        WHERE case_id=:case AND chat_id=:chat ORDER BY created_at DESC,id DESC LIMIT :limit"""),
        {"case": case_id, "chat": chat_id, "limit": limit}).mappings().all()
    history = []
    for row in rows:
        response = json.loads(decrypt(row.response_ciphertext, str(row.id).encode()))
        claims = response.get("claims") or []
        used = {support["citation_id"] for claim in claims for support in claim.get("supports") or []}
        used |= {claim["citation_id"] for claim in claims if claim.get("citation_id")}
        citations = conn.execute(text("""SELECT id,citation_ciphertext FROM chat_citation
            WHERE case_id=:case AND message_id=:id"""), {"case": case_id, "id": row.id}).mappings().all()
        prior = {f"cit-{citation['id']}": citation for citation in map(stored_citation, citations)
                 if citation["id"] in used and citation["source_type"] in source_types}
        answer = "\n\n".join(claim["text"] for claim in claims) or {
            "insufficient_basis": "(sem resposta: base insuficiente)",
            "evidence_only": "(sem resposta redigida: só trechos para conferência)"}.get(response.get("status"), "")
        history.append(({"pergunta": decrypt(row.question_ciphertext, str(row.id).encode()).decode(),
                         "resposta": answer,
                         "citacoes": [{"id": key, "rotulo": item["label"], "trecho": item["quoted_text"]}
                                      for key, item in prior.items()]}, prior))
    return history


def chunk_for(conn, case_id: UUID, version_id: str, quote: str):
    """The private chunk (and so the page) holding a verified document quote."""
    chunks = conn.execute(text("""SELECT id,page_no,text,content_sha256 FROM private_chunk
        WHERE case_id=:case AND version_id=:version ORDER BY page_no,chunk_no"""),
        {"case": case_id, "version": version_id}).mappings().all()
    # Chunking strips each line, so compare with collapsed whitespace; a quote across chunks keeps its start.
    wanted = " ".join(quote.split())
    for probe in (wanted, wanted[:40]):
        for chunk in chunks:
            if probe in " ".join(chunk.text.split()):
                return chunk
    return None
