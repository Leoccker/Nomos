export type Norm = { key: string; label: string; unit: string; title: string; name: string; aliases: string[]; unchecked_since: string | null }

export type Article = {
  norm: string
  norm_label: string
  // "Art.", "Súmula Vinculante" ou "Súmula"
  unit: string
  urn: string
  article_ref: string
  heading_path: string
  source_version_id: number
  content_sha256: string
  source_status: 'texto_consolidado' | 'revogado' | 'historico'
  excerpt: string
}
// Datas ISO; valid_to é o primeiro dia em que a redação já não vale. Sem valid_from, a lei não tem histórico verificado.
export type Period = { valid_from: string | null; valid_to: string | null; fonte_alteracao?: string | null }
export type ArticleVersion = Period & { source_version_id: number; legal_status: 'vigente' | 'revogado' | 'sem_vigencia' | null }
export type CaseLaw = Article & Period & { created_at: string; note: string; current_version_id: number | null; text_changed: boolean }
export type ArticleDetail = Article & ArticleVersion & { versions: ArticleVersion[]; text: string; source_url: string; source_sha256: string; transition: Pick<Article, 'norm' | 'norm_label' | 'article_ref'> | null }

export type CaseSection = 'documentos' | 'leis' | 'perfil'
export type CaseProfile = { client_name: string; opposing_party: string; area: string; process_number: string; notes: string }
export type Case = { id: string; number: number; title: string; is_confidential: boolean; is_owner: boolean; client_name?: string }
export type CaseDocument = { id: string; name: string; current_version_id: string | null; processing_status: string | null; version_no: number | null; latest_processing_status: string | null; latest_version_no: number | null }
export type Version = { id: string; version_no: number; processing_status: string; failure_code: string | null }
export type DocumentDetail = CaseDocument & { versions: Version[] }
// Citações antigas foram guardadas sem o período.
export type Citation = Partial<Period> & { id: string; chunk_id: string; source_type: 'legislation' | 'case_document'; source_version_id: string; content_sha256: string; excerpt: string; label: string; norm: string | null; article_ref: string | null; document_id: string | null; document_version_id: string | null; page_no: number | null; source_url: string | null; temporal_status: string }
export type ClaimSupport = { citation_id: string; quote: string }
export type Claim = { text: string; kind?: 'fact' | 'law' | 'analysis' | 'quote'; citation_id?: string; citation_ids?: string[]; supports?: ClaimSupport[] }
export type ChatMode = 'pergunta' | 'situacao'
export type Chat = { id: string; title: string; updated_at: string }
export type Message = { id: string; chat_id: string; question: string; mode: ChatMode; status: 'answered' | 'evidence_only' | 'insufficient_basis'; scope: string; nearest_topics: string[]; claims: Claim[]; citations: Citation[]; generator_status: string; generator_error?: number | null; notice: string; wording_warning?: string | null; retrieval: { incomplete?: boolean; coverage: number; counts: Record<string, number> }; created_at?: string }
export type Reader = { title: string; text: string; meta: string; source_url?: string; source_name?: string; excerpt: string }
export type AuditEvent = { id: string; actor_id: string; operation: string; outcome: string; created_at: string }
export type Vote = 'useful' | 'not_useful'
