import { useEffect, useRef, useState, type FormEvent } from 'react'
import { handleChatKeyDown } from './chat-keyboard'

type Case = { id: string; title: string; is_confidential: boolean; is_owner: boolean }
type Document = { id: string; name: string; current_version_id: string | null; processing_status: string | null; version_no: number | null; latest_processing_status: string | null; latest_version_no: number | null }
type Version = { id: string; version_no: number; processing_status: string; failure_code: string | null }
type DocumentDetail = Document & { versions: Version[] }
type Citation = { id: string; chunk_id: string; source_type: 'legislation' | 'case_document'; source_version_id: string; content_sha256: string; excerpt: string; label: string; norm: 'cf' | 'adct' | null; article_ref: string | null; document_id: string | null; document_version_id: string | null; page_no: number | null; source_url: string | null; temporal_status: string }
type ClaimSupport = { citation_id: string; quote: string }
type Claim = { text: string; kind?: 'fact' | 'law' | 'analysis' | 'quote'; citation_id?: string; citation_ids?: string[]; supports?: ClaimSupport[] }
type Message = { id: string; question: string; mode: 'pergunta' | 'situacao'; status: 'answered' | 'evidence_only' | 'insufficient_basis'; scope: string; nearest_topics: string[]; claims: Claim[]; citations: Citation[]; generator_status: string; notice: string; retrieval: { coverage: number; counts: Record<string, number> }; created_at?: string }
type Reader = { title: string; text: string; meta: string; source_url?: string; excerpt: string }
type AuditEvent = { id: string; actor_id: string; operation: string; outcome: string; created_at: string }

async function request<T>(token: string, path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { ...options, headers: { Authorization: `Bearer ${token}`, ...options.headers } })
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(typeof body?.detail === 'string' ? body.detail : `Falha na operação (HTTP ${response.status}).`)
  }
  return response.json() as Promise<T>
}

const json = (value: unknown): RequestInit => ({ headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(value) })
const statusLabel: Record<string, string> = { queued: 'Na fila', processing: 'Processando', ready: 'Pronto', partial: 'Parcial', failed: 'Falhou', cancelled: 'Cancelado' }

async function streamQuestion(token: string, caseId: string, payload: unknown, onProgress: (phase: string) => void): Promise<Omit<Message, 'question'>> {
  const response = await fetch(`/api/v1/cases/${caseId}/chat/stream`, {
    method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  })
  if (!response.ok || !response.body) throw new Error(`Falha na consulta (HTTP ${response.status}).`)
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let result: Omit<Message, 'question'> | null = null
  while (true) {
    const chunk = await reader.read()
    buffer += decoder.decode(chunk.value || new Uint8Array(), { stream: !chunk.done })
    let end = buffer.indexOf('\n\n')
    while (end >= 0) {
      const block = buffer.slice(0, end)
      buffer = buffer.slice(end + 2)
      const event = block.match(/^event: (.+)$/m)?.[1]
      const data = block.match(/^data: (.+)$/m)?.[1]
      if (data && event === 'progress') onProgress((JSON.parse(data) as { phase: string }).phase)
      if (data && event === 'result') result = JSON.parse(data) as Omit<Message, 'question'>
      if (data && event === 'error') throw new Error((JSON.parse(data) as { detail: string }).detail)
      end = buffer.indexOf('\n\n')
    }
    if (chunk.done) break
  }
  if (!result) throw new Error('A consulta terminou sem resposta verificável.')
  return result
}

export function Workspace({ token, onCorpus, onLogout }: { token: string; onCorpus: () => void; onLogout: () => void }) {
  const [cases, setCases] = useState<Case[]>([])
  const [caseId, setCaseId] = useState<string | null>(null)
  const activeCase = useRef<string | null>(null)
  activeCase.current = caseId
  const [documents, setDocuments] = useState<Document[]>([])
  const [messages, setMessages] = useState<Message[]>([])
  const [title, setTitle] = useState('')
  const [confidential, setConfidential] = useState(true)
  const [question, setQuestion] = useState('')
  const [mode, setMode] = useState<'pergunta' | 'situacao'>('pergunta')
  const [scope, setScope] = useState('all')
  const [feedback, setFeedback] = useState<Record<string, string>>({})
  const [auditEvents, setAuditEvents] = useState<AuditEvent[] | null>(null)
  const [busy, setBusy] = useState('')
  const [progress, setProgress] = useState('')
  const [error, setError] = useState('')
  const [reader, setReader] = useState<Reader | null>(null)
  const closeReader = useRef<HTMLButtonElement>(null)
  const closeAudit = useRef<HTMLButtonElement>(null)
  const messageList = useRef<HTMLDivElement>(null)
  const [caseMenu, setCaseMenu] = useState(false)
  const [caseSearch, setCaseSearch] = useState('')
  const [showNewCase, setShowNewCase] = useState(false)
  const [chatOpen, setChatOpen] = useState(false)
  const [mobileView, setMobileView] = useState<'chat' | 'documents'>('chat')
  const selected = cases.find(item => item.id === caseId)

  useEffect(() => {
    if (!reader) return
    closeReader.current?.focus()
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setReader(null) }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [reader])

  useEffect(() => {
    if (!chatOpen) return
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setChatOpen(false) }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [chatOpen])

  useEffect(() => {
    if (!auditEvents) return
    closeAudit.current?.focus()
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setAuditEvents(null) }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [auditEvents])

  useEffect(() => {
    if (messages.length) messageList.current?.scrollTo({ top: messageList.current.scrollHeight, behavior: 'smooth' })
  }, [messages.length, caseId])

  useEffect(() => {
    request<Case[]>(token, '/api/v1/cases').then(items => { setCases(items); setCaseId(current => current && items.some(item => item.id === current) ? current : items[0]?.id || null) })
      .catch(cause => setError(cause.message))
  }, [token])

  useEffect(() => {
    if (!caseId) { setDocuments([]); setMessages([]); return }
    let active = true
    setDocuments([]); setMessages([]); setAuditEvents(null); setFeedback({}); setQuestion('')
    const load = () => Promise.all([
      request<Document[]>(token, `/api/v1/cases/${caseId}/documents`),
      request<Message[]>(token, `/api/v1/cases/${caseId}/chat`),
    ]).then(([docs, chat]) => { if (active) { setDocuments(docs); setMessages([...chat].reverse()) } })
      .catch(cause => { if (active) setError(cause.message) })
    load()
    const interval = window.setInterval(() => { if (active) request<Document[]>(token, `/api/v1/cases/${caseId}/documents`).then(items => { if (active) setDocuments(items) }).catch(() => undefined) }, 5000)
    return () => { active = false; window.clearInterval(interval) }
  }, [caseId, token])

  async function createCase(event: FormEvent) {
    event.preventDefault(); setBusy('case'); setError('')
    try {
      const item = await request<Case>(token, '/api/v1/cases', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title, is_confidential: confidential }) })
      setCases(current => [item, ...current]); setDocuments([]); setMessages([]); setReader(null); setQuestion('')
      activeCase.current = item.id; setCaseId(item.id); setTitle(''); setCaseMenu(false); setShowNewCase(false); setMobileView('chat')
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy('') }
  }

  async function upload(file: File) {
    if (!caseId) return
    const targetCase = caseId
    setBusy('upload'); setError('')
    try {
      const extension = file.name.split('.').pop()?.toLowerCase()
      const media = extension === 'pdf' ? 'application/pdf' : extension === 'docx' ? 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' : extension === 'txt' ? 'text/plain' : null
      if (!media) throw new Error('Envie um arquivo PDF, DOCX ou TXT.')
      if (file.size > 20 * 1024 * 1024) throw new Error('O arquivo excede o limite de 20 MiB.')
      await request(token, `/api/v1/cases/${targetCase}/documents`, { method: 'POST', headers: { 'Content-Type': media, 'X-Filename': file.name }, body: file })
      const items = await request<Document[]>(token, `/api/v1/cases/${targetCase}/documents`)
      if (activeCase.current === targetCase) setDocuments(items)
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy('') }
  }

  async function send(event: FormEvent) {
    event.preventDefault()
    if (busy === 'chat' || !caseId || question.trim().length < 3) return
    const targetCase = caseId
    const asked = question.trim(); setBusy('chat'); setProgress('Preparando consulta'); setError('')
    try {
      const response = await streamQuestion(token, targetCase, { question: asked, scope, mode }, phase => {
        if (activeCase.current === targetCase) setProgress(phase === 'retrieving' ? 'Buscando fontes' : 'Verificando citações')
      })
      if (activeCase.current === targetCase) { setMessages(current => [...current, { ...response, question: asked }]); setQuestion('') }
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy(''); setProgress('') }
  }

  async function vote(messageId: string, value: 'useful' | 'not_useful') {
    if (!caseId) return
    setError('')
    try {
      await request(token, `/api/v1/cases/${caseId}/chat/${messageId}/feedback`, { method: 'POST', ...json({ vote: value }) })
      setFeedback(current => ({ ...current, [messageId]: value }))
    } catch (cause) { setError((cause as Error).message) }
  }

  async function openAudit() {
    if (!caseId) return
    const targetCase = caseId
    setBusy('audit'); setError('')
    try {
      const events = await request<AuditEvent[]>(token, `/api/v1/cases/${targetCase}/auditoria`)
      if (activeCase.current === targetCase) setAuditEvents(events)
    }
    catch (cause) { setError((cause as Error).message) }
    finally { setBusy('') }
  }

  async function openCitation(citation: Citation, supportingQuote?: string) {
    const targetCase = caseId
    setBusy('reader'); setError('')
    try {
      if (citation.source_type === 'legislation') {
        const source = await request<{ text: string; source_version_id: number; content_sha256: string; source_url: string; article_ref: string; norm: string }>(token, `/api/v1/corpus/versions/${citation.source_version_id}`)
        if (activeCase.current === targetCase) { setReader({ title: citation.label, text: source.text, excerpt: supportingQuote || citation.excerpt,
          meta: `Versão #${source.source_version_id} · SHA-256 do trecho ${citation.content_sha256} · SHA-256 do artigo ${source.content_sha256} · texto consolidado; vigência em data específica não verificada`, source_url: source.source_url }); setChatOpen(false); setMobileView('documents') }
      } else {
        const source = await request<{ text: string | null; version_no: number; processing_status: string; pages: { page_no: number; warning: string | null }[] }>(token,
          `/api/v1/cases/${caseId}/documents/${citation.document_id}/versions/${citation.document_version_id}/text`)
        if (activeCase.current === targetCase) { setReader({ title: citation.label, text: source.text || '', excerpt: supportingQuote || citation.excerpt,
          meta: `Versão ${source.version_no} · página ${citation.page_no} · SHA-256 do trecho ${citation.content_sha256} · ${statusLabel[source.processing_status] || source.processing_status}` }); setChatOpen(false); setMobileView('documents') }
      }
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy('') }
  }

  async function openDocument(document: Document) {
    if (!document.current_version_id || !caseId) return
    const targetCase = caseId
    setBusy('reader'); setError('')
    try {
      const detail = await request<DocumentDetail>(token, `/api/v1/cases/${caseId}/documents/${document.id}`)
      const version = detail.versions.find(item => item.id === document.current_version_id)
      const source = await request<{ text: string | null; pages: { page_no: number; warning: string | null }[] }>(token,
        `/api/v1/cases/${caseId}/documents/${document.id}/versions/${document.current_version_id}/text`)
      if (activeCase.current === targetCase) { setReader({ title: document.name, text: source.text || '', excerpt: '', meta: `Versão ${version?.version_no} · ${statusLabel[version?.processing_status || ''] || ''} · ${source.pages.length} página(s)` }); setChatOpen(false); setMobileView('documents') }
    } catch (cause) { setError((cause as Error).message) }
    finally { setBusy('') }
  }

  return <div className={`workspace-shell mobile-${mobileView}`}>
    <aside className={`workspace-sidebar ${caseMenu ? 'show' : ''}`} aria-label="Navegação principal">
      <div className="brand-block"><div className="brand-mark">N</div><div className="brand-copy"><strong>Nomos</strong><span>Copiloto Jurídico</span></div></div>
      <button className="sidebar-new-case" onClick={() => { setShowNewCase(true); setMobileView('documents'); setCaseMenu(false) }}>+ Novo caso</button>
      <label className="visually-hidden" htmlFor="case-search">Buscar caso</label>
      <input className="case-search" id="case-search" type="search" placeholder="Buscar caso..." value={caseSearch} onChange={event => setCaseSearch(event.target.value)} />
      <div className="side-section-label">CASOS</div>
      <nav className="case-nav" aria-label="Casos">
        {cases.filter(item => item.title.toLocaleLowerCase('pt-BR').includes(caseSearch.toLocaleLowerCase('pt-BR'))).map(item =>
          <button key={item.id} className={`case-nav-item ${caseId === item.id ? 'active' : ''}`} onClick={() => { activeCase.current = item.id; setDocuments([]); setMessages([]); setQuestion(''); setCaseId(item.id); setCaseMenu(false); setReader(null); setAuditEvents(null); setShowNewCase(false); setMobileView('chat') }}>
            <strong>{item.title}</strong><small>{item.is_confidential ? '🔒 Confidencial' : 'Caso normal'}</small>
          </button>)}
        {cases.length === 0 && <p className="sidebar-empty">Nenhum caso ainda. Crie o primeiro para começar.</p>}
      </nav>
      <div className="sidebar-spacer" />
      <button className="side-link sidebar-library" onClick={onCorpus}><span className="side-icon">§</span> Constituição e ADCT</button>
      <button className="side-link logout-side" onClick={onLogout}>Sair da conta</button>
    </aside>
    {caseMenu && <button className="mobile-dim" aria-label="Fechar menu" onClick={() => setCaseMenu(false)} />}

    <main className="workspace-main">
      <div className="workspace-mobile"><button aria-label="Abrir menu" onClick={() => setCaseMenu(true)}>☰</button><strong>Nomos</strong><button onClick={() => setMobileView('chat')}>Copiloto</button></div>
      <header className="case-header">
        <span className="case-breadcrumb">Casos / {selected?.title || 'Novo caso'}</span>
        <div className="case-title-row"><div><h1>{selected?.title || 'Meus casos'}</h1>{selected && <span className={`case-mode ${selected.is_confidential ? 'private' : ''}`}>{selected.is_confidential ? '🔒 Confidencial' : 'Em andamento'}</span>}</div>
          {selected?.is_owner && <button className="audit-link" onClick={openAudit} disabled={busy === 'audit'}>Ver auditoria</button>}
        </div>
        <p>{selected ? selected.is_confidential ? 'Evidências locais · Constituição, ADCT e documentos deste caso' : 'Constituição, ADCT e documentos deste caso' : 'Crie um caso para reunir documentos e perguntas.'}</p>
        <nav className="case-tabs" aria-label="Seções do caso"><button className="active" aria-current="page" onClick={() => setMobileView('documents')}>Documentos</button><button onClick={onCorpus}>Lei aplicável</button><button className="chat-tab" onClick={() => { setChatOpen(true); setMobileView('chat') }}>Copiloto</button></nav>
      </header>
      {error && <div className="error-card" role="alert"><strong>Não foi possível concluir.</strong><p>{error}</p><button onClick={() => setError('')}>Fechar</button></div>}
      <div className="case-content">
        {(showNewCase || !selected) && <form className="new-case-card" onSubmit={createCase}><h2>Novo caso</h2><div className="new-case-controls"><label className="visually-hidden" htmlFor="case-title">Nome do caso</label><input id="case-title" required maxLength={180} placeholder="Nome do caso" value={title} onChange={event => setTitle(event.target.value)} /><label className="checkline"><input type="checkbox" checked={confidential} onChange={event => setConfidential(event.target.checked)} /> Confidencial</label><button type="submit" disabled={busy === 'case'}>Criar caso</button>{selected && <button type="button" className="cancel-case" onClick={() => setShowNewCase(false)}>Cancelar</button>}</div></form>}
        {!selected ? <div className="workspace-empty"><span>◇</span><h2>Nenhum caso selecionado</h2><p>Crie um caso para enviar documentos e consultar fontes.</p></div> : <>
          <section className="documents-panel" aria-label="Documentos do caso">
            <div className="documents-heading"><h2>Documentos do caso</h2><span>{documents.length} {documents.length === 1 ? 'arquivo' : 'arquivos'}</span></div>
            <label className={`upload-control ${documents.length ? 'compact' : ''}`} onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); const file = event.dataTransfer.files[0]; if (file) upload(file) }}>
              <span className="upload-icon">⇧</span><strong>{busy === 'upload' ? 'Enviando arquivo…' : documents.length ? 'Enviar outro documento' : 'Arraste arquivos aqui ou clique para enviar'}</strong><small>PDF, DOCX ou TXT · até 20 MiB</small>
              <input type="file" accept=".pdf,.docx,.txt" disabled={busy === 'upload'} onChange={event => { const file = event.target.files?.[0]; if (file) upload(file); event.target.value = '' }} />
            </label>
            {documents.length === 0 ? <p className="empty-docs">Os documentos enviados aparecerão aqui. Você também pode perguntar ao copiloto apenas sobre a Constituição e o ADCT.</p> : <ul className="document-list">{documents.map(document => <li key={document.id}><button onClick={() => openDocument(document)} disabled={!document.current_version_id}><span className="file-badge">{document.name.split('.').pop()?.toUpperCase() || 'ARQ'}</span><span className="file-summary"><strong>{document.name}</strong><small>Versão {document.latest_version_no || document.version_no || '—'} · {statusLabel[document.latest_processing_status || document.processing_status || 'queued'] || document.latest_processing_status}</small>{document.current_version_id && document.latest_version_no !== document.version_no && <small>Versão disponível: {document.version_no}</small>}</span><span className="file-open">{document.current_version_id ? 'Abrir texto ›' : 'Aguarde'}</span></button></li>)}</ul>}
          </section>
          {reader && <section className="source-reader" aria-labelledby="reader-title"><header><div><span className="section-overline">FONTE E VERSÃO</span><h2 id="reader-title">{reader.title}</h2></div><button ref={closeReader} onClick={() => setReader(null)} aria-label="Fechar fonte">×</button></header><p className="reader-meta">{reader.meta}</p>{reader.excerpt && <blockquote>{reader.excerpt}</blockquote>}<div className="modal-fulltext">{reader.text || 'Não há texto extraído para esta versão.'}</div>{reader.source_url && <a href={reader.source_url} target="_blank" rel="noreferrer">Abrir original no Planalto ↗</a>}</section>}
          <div className="source-caution"><span>ℹ</span><p>O texto consolidado da Constituição e do ADCT não confirma vigência em uma data específica. Confira a versão e a origem ao usar uma citação.</p></div>
        </>}
      </div>
    </main>

    {chatOpen && <button className="copilot-dim" aria-label="Fechar copiloto" onClick={() => setChatOpen(false)} />}
    <aside className={`copilot-panel ${chatOpen ? 'open' : ''}`} aria-label="Copiloto Jurídico">
      <header className="copilot-header"><button className="copilot-menu" onClick={() => setCaseMenu(true)} aria-label="Abrir casos">☰</button><div className="copilot-title"><strong>Copiloto Jurídico</strong><span>{selected ? `Sobre: ${selected.title}` : 'Selecione um caso para começar'}</span></div><div className="copilot-header-actions"><button onClick={() => messageList.current?.scrollTo({ top: 0, behavior: 'smooth' })} disabled={!messages.length}>Histórico</button><button className="copilot-close" onClick={() => { setChatOpen(false); setMobileView('documents') }} aria-label="Fechar copiloto">×</button></div></header>
      <div className="copilot-mode"><div className="mode-switch" role="group" aria-label="Tipo de consulta"><button type="button" className={mode === 'pergunta' ? 'selected' : ''} aria-pressed={mode === 'pergunta'} onClick={() => setMode('pergunta')}>Pergunta</button><button type="button" className={mode === 'situacao' ? 'selected' : ''} aria-pressed={mode === 'situacao'} onClick={() => setMode('situacao')}>Descrever situação</button></div><small>{selected?.is_confidential ? '🔒 Apenas evidências locais' : 'Fontes do caso e corpus público'}</small></div>
      <div className="message-list" ref={messageList} aria-live="polite">
        {!selected ? <div className="workspace-empty"><span>◇</span><h3>Nenhum caso selecionado</h3><p>Crie ou selecione um caso para conversar. Cada conversa fica dentro do seu caso.</p><button onClick={() => { setChatOpen(false); setMobileView('documents'); setShowNewCase(true) }}>Criar caso</button></div> : messages.length === 0 ? <div className="workspace-empty"><span>§</span><h3>Comece com uma pergunta</h3><p>Consulte a Constituição, o ADCT ou documentos prontos deste caso.</p></div> : messages.map(message => <article className="conversation-entry" key={message.id}>
          <div className="chat-question"><small>{message.mode === 'situacao' ? 'SITUAÇÃO' : 'PERGUNTA'}</small><p>{message.question}</p></div>
          <div className={`chat-answer status-${message.status}`}><span className="answer-status">{message.status === 'answered' ? 'Resposta com fontes' : message.status === 'evidence_only' ? 'Evidências encontradas' : 'Base insuficiente'}</span>
            {message.status === 'insufficient_basis' ? <><p>{message.generator_status === 'no_supported_claims' ? 'Encontrei fontes, mas não consegui confirmar uma resposta com elas.' : 'Não encontrei suporte suficiente nas fontes consultadas para responder com segurança.'}</p>{message.nearest_topics?.length > 0 && <p>Fontes próximas: {message.nearest_topics.join(' · ')}</p>}</> : <>
              {message.claims.length > 0 ? <div className="claim-list">{message.claims.map((claim, index) => {
                const supports = claim.supports?.length ? claim.supports : claim.citation_id ? [{ citation_id: claim.citation_id, quote: '' }] : []
                const kindLabel = { fact: 'O que aconteceu', law: 'Constituição', analysis: 'Análise inicial', quote: 'Trecho da fonte' }[claim.kind || 'quote']
                return <p key={index}>{claim.kind && claim.kind !== 'quote' && <strong className="claim-kind">{kindLabel}</strong>}{claim.text}{' '}{supports.map((support, sourceIndex) => <button key={`${support.citation_id}-${sourceIndex}`} onClick={() => { const item = message.citations.find(citation => citation.id === support.citation_id); if (item) openCitation(item, support.quote) }} aria-label={`Abrir fonte ${sourceIndex + 1} da afirmação ${index + 1}`}>[{sourceIndex + 1}]</button>)}</p>
              })}</div> : <p>Encontrei estes trechos para você conferir. Ainda não há resposta redigida por um modelo generativo.</p>}
              <div className="citation-list">{message.citations.map(citation => <button key={citation.id} onClick={() => openCitation(citation)}><strong>{citation.label}</strong><small>{citation.excerpt.slice(0, 130)}{citation.excerpt.length > 130 ? '…' : ''}</small></button>)}</div>
            </>}
            {message.generator_status === 'validated' && <p className="answer-foot">Texto gerado por IA; confira os trechos usados em cada afirmação.</p>}
            <p className="answer-foot">Escopo: {message.scope === 'all' ? 'todas as fontes' : message.scope === 'public' ? 'Constituição e ADCT' : 'documentos do caso'} · {message.notice}</p>
          </div>
          <div className="answer-feedback" aria-label="Avaliar utilidade"><span>Útil?</span><button onClick={() => vote(message.id, 'useful')} disabled={Boolean(feedback[message.id])}>Útil</button><button onClick={() => vote(message.id, 'not_useful')} disabled={Boolean(feedback[message.id])}>Não útil</button>{feedback[message.id] && <small>Obrigado.</small>}</div>
        </article>)}
      </div>
      {error && <div className="chat-error" role="alert">{error}</div>}
      {selected && <form className="ask-form" onSubmit={send}><label className="visually-hidden" htmlFor="question">{mode === 'pergunta' ? 'Pergunte sobre as fontes' : 'Descreva a situação'}</label><textarea id="question" rows={3} required minLength={3} maxLength={2000} placeholder={mode === 'pergunta' ? 'Pergunte sobre a Constituição, o ADCT ou o caso...' : 'Descreva a situação para localizar dispositivos...'} value={question} onChange={event => setQuestion(event.target.value)} onKeyDown={event => handleChatKeyDown(event, busy === 'chat')} /><div className="ask-actions"><label className="visually-hidden" htmlFor="scope">Fontes consultadas</label><select id="scope" value={scope} onChange={event => setScope(event.target.value)}><option value="all">Todas as fontes</option><option value="public">Constituição e ADCT</option><option value="case">Documentos do caso</option></select><button disabled={busy === 'chat'} type="submit">{busy === 'chat' ? 'Buscando…' : 'Enviar'}</button></div>{busy === 'chat' ? <p role="status">{progress}. A resposta aparecerá após a verificação.</p> : <p>Enter envia · Shift+Enter quebra a linha. As evidências mostram a fonte e a versão consultada.</p>}</form>}
    </aside>
    {auditEvents && <div className="reader-modal-wrap" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) setAuditEvents(null) }}><section className="reader-modal" role="dialog" aria-modal="true" aria-labelledby="audit-title"><header><div><span className="section-overline">REGISTRO DO CASO</span><h2 id="audit-title">Auditoria</h2></div><button ref={closeAudit} onClick={() => setAuditEvents(null)} aria-label="Fechar auditoria">×</button></header><p className="reader-meta">Eventos de acesso e alteração, sem conteúdo de perguntas ou documentos.</p>{auditEvents.length ? <ul className="audit-list">{auditEvents.map(event => <li key={event.id}><strong>{event.operation}</strong><span>{new Date(event.created_at).toLocaleString('pt-BR')} · {event.outcome}</span></li>)}</ul> : <p>Nenhum evento registrado.</p>}</section></div>}
  </div>
}
