import { useEffect, useRef, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { ErrorCard } from '../../components/ErrorCard'
import { SkipLink } from '../../components/SkipLink'
import { useEscape, useTitle } from '../../hooks/a11y'
import { json, mediaType, request, streamQuestion } from '../../lib/api'
import { goCase, goChat } from '../../hooks/useHash'
import { lawKey } from '../../lib/citations'
import { answerLabel, chatTitle, itemName, periodLabel, sourceLabel, sourceName, statusLabel } from '../../lib/labels'
import type { AuditEvent, Case, CaseDocument, CaseSection, Chat, ChatMode, Citation, CaseLaw, DocumentDetail, Period, Reader, Vote } from '../../lib/types'
import type { Question } from './AskForm'
import { AuditDialog } from './AuditDialog'
import { CaseHeader } from './CaseHeader'
import { DeleteAccountDialog } from './DeleteAccountDialog'
import { DeleteDialog } from './DeleteDialog'
import { CaseSidebar } from './CaseSidebar'
import { CopilotPanel } from './CopilotPanel'
import { DocumentsPanel } from './DocumentsPanel'
import { LawsPanel } from './LawsPanel'
import { NewCaseForm } from './NewCaseForm'
import { ProfilePanel } from './ProfilePanel'
import { SourceReader } from './SourceReader'
import { useCaseData } from './useCaseData'

type Props = { token: string; caseId: string | null; section: CaseSection; requestedChat: string | null; onSelectCase: (id: string) => void; onCorpus: () => void; onLogout: () => void }
type LegislationText = Period & { unit: string; norm_label: string; text: string; source_version_id: number; content_sha256: string; source_url: string }
type VersionText = { text: string | null; version_no: number; processing_status: string; pages: { page_no: number; warning: string | null }[] }

export function WorkspacePage({ token, caseId: requestedId, section, requestedChat, onSelectCase, onCorpus, onLogout }: Props) {
  const [error, setError] = useState('')
  const { cases, setCases, caseId, documents, list, setChats, chatId, messages, failed, setConversation, retry, laws, setLaws, isActive, refreshDocuments } = useCaseData(token, requestedId, requestedChat, setError)
  const selected = cases.find(item => item.id === caseId)
  const [mode, setMode] = useState<ChatMode>('pergunta')
  const [feedback, setFeedback] = useState<Record<string, string>>({})
  const [auditEvents, setAuditEvents] = useState<AuditEvent[] | null>(null)
  const [deleting, setDeleting] = useState<Case | null>(null)
  const [deletingChat, setDeletingChat] = useState<Chat | null>(null)
  const [deletingDocument, setDeletingDocument] = useState<CaseDocument | null>(null)
  const [deletingAccount, setDeletingAccount] = useState(false)
  const [busy, setBusy] = useState('')
  // Pergunta em andamento; só aparece no chat em que foi feita.
  const [pending, setPending] = useState<(Question & { caseId: string; chatId: string | null }) | null>(null)
  const answering = useRef<AbortController | null>(null)
  // Chat ou caso em exclusão: o servidor pode interromper a resposta dele antes de confirmar a exclusão.
  const removing = useRef('')
  const [announce, setAnnounce] = useState('')
  const [reader, setReader] = useState<Reader | null>(null)
  const [caseMenu, setCaseMenu] = useState(false)
  const [showNewCase, setShowNewCase] = useState(false)
  const [chatOpen, setChatOpen] = useState(false)
  const [mobileView, setMobileView] = useState<'chat' | 'documents'>(section !== 'documentos' ? 'documents' : 'chat')
  const copilot = useRef<HTMLElement>(null)
  const opener = useRef<HTMLElement | null>(null)
  useTitle(`${selected?.title ?? 'Meus casos'} · Nomos`)

  // Devolve o foco a quem abriu o leitor, a auditoria ou o copiloto.
  const remember = () => { opener.current = document.activeElement as HTMLElement | null }
  const restore = () => { opener.current?.focus(); opener.current = null }
  const dismissReader = () => { setReader(null); restore() }
  const dismissAudit = () => { setAuditEvents(null); restore() }
  const dismissDelete = () => { setDeleting(null); setDeletingChat(null); setDeletingDocument(null); setDeletingAccount(false); restore() }
  const dismissChat = () => { setChatOpen(false); restore() }

  useEscape(chatOpen && !deletingChat, dismissChat)
  useEffect(() => { if (chatOpen) copilot.current?.focus() }, [chatOpen])
  useEffect(() => { setAuditEvents(null); setFeedback({}) }, [caseId])

  // Executa uma ação marcando `busy` e mostrando o erro, se houver.
  async function run(kind: string, action: () => Promise<void>) {
    setBusy(kind); setError('')
    try { await action() }
    catch (cause) { setError((cause as Error).message) }
    // Uma resposta que termina no meio de uma exclusão não pode destravar o diálogo dela.
    finally { setBusy(current => current === kind ? '' : current) }
  }

  const showReader = (value: Reader) => { setReader(value); setChatOpen(false); setMobileView('documents') }

  async function createCase(title: string, confidential: boolean) {
    let created = false
    await run('case', async () => {
      const item = await request<Case>(token, '/api/v1/cases', { method: 'POST', ...json({ title, is_confidential: confidential }) })
      setCases(current => [item, ...current]); setReader(null)
      onSelectCase(item.id); setCaseMenu(false); setShowNewCase(false); setMobileView('chat')
      created = true
    })
    return created
  }

  async function deleteCase() {
    if (!deleting) return
    const target = deleting.id
    removing.current = target
    await run('delete', async () => {
      await request(token, `/api/v1/cases/${target}`, { method: 'DELETE' })
      if (pending?.caseId === target) answering.current?.abort()
      setCases(current => current.filter(item => item.id !== target))
      // Só sai do caso aberto se foi ele o excluído.
      if (target === caseId) {
        const next = cases.find(item => item.id !== target)
        setReader(null); if (next) onSelectCase(next.id); else location.hash = ''
      }
    })
    removing.current = ''
    // Fecha também na falha (e a gaveta do celular), para o aviso de erro da página ficar visível.
    // O foco volta depois que o diálogo sai: enquanto ele está aberto, o resto da página é inerte.
    setCaseMenu(false); setDeleting(null); setTimeout(restore)
  }

  function selectCase(id: string) {
    onSelectCase(id); setCaseMenu(false); setReader(null); setAuditEvents(null); setShowNewCase(false); setMobileView('chat')
  }

  const upload = (file: File) => caseId && run('upload', async () => {
    const media = mediaType(file.name)
    if (!media) throw new Error('Envie um arquivo PDF, DOCX ou TXT.')
    if (file.size > 20 * 1024 * 1024) throw new Error('O arquivo excede o limite de 20 MiB.')
    await request(token, `/api/v1/cases/${caseId}/documents`, { method: 'POST', headers: { 'Content-Type': media, 'X-Filename': file.name }, body: file })
    refreshDocuments()
  })

  async function ask(payload: Question) {
    if (pending || !caseId || !messages) return false
    const targetCase = caseId, targetChat = chatId
    const controller = answering.current = new AbortController()
    setPending({ ...payload, caseId: targetCase, chatId: targetChat }); setAnnounce('')
    let settled = false
    await run('chat', async () => {
      const response = await streamQuestion(token, targetCase, { ...payload, chat_id: targetChat }, () => undefined, controller.signal)
        // Interrompida porque o chat ou o caso foi excluído: não é erro.
        .catch(cause => { if (controller.signal.aborted || [targetCase, targetChat].includes(removing.current)) return null; throw cause })
      settled = true
      if (!response) return
      const shown = isActive(targetCase, targetChat)
      setChats(targetCase, current => [
        { id: response.chat_id, title: current.find(item => item.id === response.chat_id)?.title ?? chatTitle(payload.question), updated_at: new Date().toISOString() },
        ...current.filter(item => item.id !== response.chat_id)])
      if (!shown) return
      setConversation(current => ({ chatId: response.chat_id, items: [...(current.items ?? []), { ...response, question: payload.question }] }))
      if (!targetChat) goChat(targetCase, response.chat_id, true)
      setAnnounce(response.generator_status === 'unavailable' ? 'Sistema indisponível; tente de novo em instantes' : `Resposta recebida: ${answerLabel[response.status]}`)
    })
    setPending(null)
    // A pergunta só volta para o campo se falhou e o chat dela continua aberto.
    return settled || !isActive(targetCase, targetChat)
  }

  async function deleteChat() {
    if (!deletingChat || !caseId) return
    const target = removing.current = deletingChat.id
    await run('delete-chat', async () => {
      await request(token, `/api/v1/cases/${caseId}/chat/${target}`, { method: 'DELETE' })
      if (pending?.chatId === target) answering.current?.abort()
      setChats(caseId, current => current.filter(item => item.id !== target))
      if (target === chatId) goCase(caseId, section)
      setError(''); setAnnounce('Chat excluído')
      // O botão que abriu o diálogo sumiu com o chat.
      opener.current = copilot.current
    })
    removing.current = ''
    setDeletingChat(null); setTimeout(restore)
  }

  async function deleteDocument() {
    if (!deletingDocument || !caseId) return
    const target = deletingDocument.id
    await run('delete-document', async () => {
      await request(token, `/api/v1/cases/${caseId}/documents/${target}`, { method: 'DELETE' })
      // O leitor pode estar mostrando o texto do documento que acabou de sair.
      setReader(null); refreshDocuments(); setAnnounce('Documento excluído')
      // O botão que abriu o diálogo sumiu com o documento.
      opener.current = document.getElementById('main')
    })
    setDeletingDocument(null); setTimeout(restore)
  }

  async function vote(messageId: string, value: Vote) {
    if (!caseId) return
    setError('')
    try {
      await request(token, `/api/v1/cases/${caseId}/chat/${messageId}/feedback`, { method: 'POST', ...json({ vote: value }) })
      setFeedback(current => ({ ...current, [messageId]: value }))
    } catch (cause) { setError((cause as Error).message) }
  }

  async function saveLaw(sourceVersionId: number, label: string) {
    if (!caseId) return
    const targetCase = caseId
    setError('')
    try {
      const law = await request<CaseLaw>(token, `/api/v1/cases/${targetCase}/laws`, { method: 'POST', ...json({ source_version_id: sourceVersionId }) })
      if (isActive(targetCase)) {
        setLaws(current => current.some(item => lawKey(item) === lawKey(law)) ? current : [law, ...current])
        setAnnounce(`${label} adicionada às leis aplicáveis`)
      }
    } catch (cause) { setError((cause as Error).message) }
  }

  const addLaw = (citation: Citation) => saveLaw(Number(citation.source_version_id), citation.label)

  async function saveNote(law: CaseLaw, note: string): Promise<boolean> {
    if (!caseId) return false
    const targetCase = caseId
    setError('')
    try {
      const updated = await request<CaseLaw>(token, `/api/v1/cases/${targetCase}/laws/${law.source_version_id}`, { method: 'PATCH', ...json({ note }) })
      if (isActive(targetCase)) {
        setLaws(current => current.map(item => item.source_version_id === updated.source_version_id ? updated : item))
        setAnnounce(`Nota de ${law.norm_label} · ${itemName(law)} salva`)
      }
      return true
    } catch (cause) { setError((cause as Error).message); return false }
  }

  async function removeLaw(law: CaseLaw) {
    if (!caseId) return
    const targetCase = caseId
    setError('')
    try {
      await request(token, `/api/v1/cases/${targetCase}/laws/${law.source_version_id}`, { method: 'DELETE' })
      if (isActive(targetCase)) {
        setLaws(current => current.filter(item => item.source_version_id !== law.source_version_id))
        setAnnounce(`${law.norm_label} · ${itemName(law)} removido das leis aplicáveis`)
      }
    } catch (cause) { setError((cause as Error).message) }
  }

  async function legislationReader(versionId: number | string, title: string, excerpt: string, quoteSha?: string): Promise<Reader> {
    const source = await request<LegislationText>(token, `/api/v1/corpus/versions/${versionId}`)
    return { title, text: source.text, excerpt, source_url: source.source_url, source_name: sourceName(source),
      meta: `Versão #${source.source_version_id} · ${quoteSha ? `SHA-256 do trecho ${quoteSha} · ` : ''}SHA-256 do texto ${source.content_sha256} · ${source.valid_from ? `vigente de ${periodLabel(source)}, ${sourceLabel(source)}` : `${source.unit === 'Art.' ? 'texto consolidado' : `enunciado do ${source.norm_label}`}; vigência em data específica não verificada`}` }
  }

  function openLaw(law: CaseLaw) {
    const targetCase = caseId
    remember()
    run('reader', async () => {
      const value = await legislationReader(law.source_version_id, `${law.norm_label} · ${itemName(law)}`, '')
      if (isActive(targetCase)) showReader(value)
    })
  }

  function openCurrentLaw(law: CaseLaw) {
    const targetCase = caseId
    remember()
    run('reader', async () => {
      const value = await legislationReader(law.current_version_id!, `${law.norm_label} · ${itemName(law)} · texto atual`, '')
      if (isActive(targetCase)) showReader(value)
    })
  }

  function openAudit() {
    if (!caseId) return
    const targetCase = caseId
    remember()
    run('audit', async () => {
      const events = await request<AuditEvent[]>(token, `/api/v1/cases/${targetCase}/auditoria`)
      if (isActive(targetCase)) setAuditEvents(events)
    })
  }

  function openCitation(citation: Citation, supportingQuote?: string) {
    const targetCase = caseId
    const excerpt = supportingQuote || citation.excerpt
    remember()
    run('reader', async () => {
      if (citation.source_type === 'legislation') {
        const value = await legislationReader(citation.source_version_id, citation.label, excerpt, citation.content_sha256)
        if (isActive(targetCase)) showReader(value)
      } else {
        const source = await request<VersionText>(token, `/api/v1/cases/${caseId}/documents/${citation.document_id}/versions/${citation.document_version_id}/text`)
        if (isActive(targetCase)) showReader({ title: citation.label, text: source.text || '', excerpt,
          meta: `Versão ${source.version_no} · página ${citation.page_no} · SHA-256 do trecho ${citation.content_sha256} · ${statusLabel[source.processing_status] || source.processing_status}` })
      }
    })
  }

  function openDocument(item: CaseDocument) {
    if (!item.current_version_id || !caseId) return
    const targetCase = caseId
    remember()
    run('reader', async () => {
      const detail = await request<DocumentDetail>(token, `/api/v1/cases/${caseId}/documents/${item.id}`)
      const version = detail.versions.find(entry => entry.id === item.current_version_id)
      const source = await request<VersionText>(token, `/api/v1/cases/${caseId}/documents/${item.id}/versions/${item.current_version_id}/text`)
      if (isActive(targetCase)) showReader({ title: item.name, text: source.text || '', excerpt: '',
        meta: `Versão ${version?.version_no} · ${statusLabel[version?.processing_status || ''] || ''} · ${source.pages.length} página(s)` })
    })
  }

  const newCase = () => { setShowNewCase(true); setMobileView('documents'); setCaseMenu(false) }

  return <div className="grid h-screen min-h-[560px] grid-cols-[282px_minmax(0,1fr)_auto] overflow-hidden bg-paper max-laptop:grid-cols-[252px_minmax(0,1fr)] max-mobile:block max-mobile:h-dvh max-mobile:min-h-0">
    <SkipLink />
    <CaseSidebar cases={cases} caseId={caseId} open={caseMenu} onClose={() => setCaseMenu(false)} onNewCase={newCase} onSelect={selectCase} onDelete={item => { remember(); setDeleting(item) }} onCorpus={onCorpus} onLogout={onLogout} onDeleteAccount={() => { remember(); setDeletingAccount(true) }} />

    <main className={`flex min-h-0 min-w-0 flex-col overflow-y-auto bg-paper max-mobile:h-dvh ${mobileView === 'chat' ? 'max-mobile:hidden' : ''}`} id="main" tabIndex={-1}>
      <div className="focus-on-dark hidden items-center justify-between bg-navy-dark px-4 py-2.5 text-white max-mobile:flex">
        <button className="min-h-[38px] p-[7px]" aria-label="Abrir menu" onClick={() => setCaseMenu(true)}><span aria-hidden="true">☰</span></button>
        <strong>Nomos</strong>
        <button className="min-h-[38px] p-[7px]" onClick={() => setMobileView('chat')}>Copiloto</button>
      </div>
      <CaseHeader
        selected={selected}
        auditBusy={busy === 'audit'}
        onAudit={openAudit}
        onDelete={() => { remember(); setDeleting(selected ?? null) }}
        section={section}
        onDocuments={() => { setMobileView('documents'); if (caseId) goCase(caseId, 'documentos', requestedChat) }}
        onLaws={() => { setMobileView('documents'); if (caseId) goCase(caseId, 'leis', requestedChat) }}
        onProfile={() => { setMobileView('documents'); if (caseId) goCase(caseId, 'perfil', requestedChat) }}
        onChat={() => { remember(); setChatOpen(true); setMobileView('chat') }}
      />
      {error && <ErrorCard className="mx-[clamp(20px,2.5vw,36px)] mt-3.5" title="Não foi possível concluir." message={error} action="Fechar" onAction={() => setError('')} />}
      <div className="flex min-w-0 flex-col gap-4 px-[clamp(20px,2.5vw,36px)] pt-[22px] pb-10 max-mobile:px-[17px] max-mobile:pt-4 max-mobile:pb-7">
        {(showNewCase || !selected) && <NewCaseForm busy={busy === 'case'} onCreate={createCase} onCancel={selected ? () => setShowNewCase(false) : undefined} />}
        {!selected
          ? <EmptyState icon="◇" title="Nenhum caso selecionado">Crie um caso para enviar documentos e consultar fontes.</EmptyState>
          : <>
            {section === 'perfil'
              ? <ProfilePanel key={selected.id} token={token} caseId={selected.id} canEdit={selected.is_owner} onError={setError} />
              : section === 'leis'
              ? <LawsPanel laws={laws} onOpen={openLaw} onRemove={removeLaw} onOpenCurrent={openCurrentLaw} onSaveNote={saveNote} onAdd={article => saveLaw(article.source_version_id, `${article.norm_label} · Art. ${article.article_ref}`)} />
              : <DocumentsPanel documents={documents} uploading={busy === 'upload'} canDelete={selected.is_owner} onUpload={upload} onOpen={openDocument} onDelete={item => { remember(); setDeletingDocument(item) }} />}
            {reader && <SourceReader reader={reader} onClose={dismissReader} />}
            <div className="mt-[18px] flex gap-2 rounded-md bg-amber-bg p-[11px] text-amber">
              <span className="text-16" aria-hidden="true">ℹ</span>
              <p className="text-12 leading-[1.55]">Só a Constituição e o ADCT têm as redações por data. Nas outras leis, o texto consolidado não confirma vigência em uma data específica. Confira a versão e a origem ao usar uma citação.</p>
            </div>
          </>}
      </div>
    </main>

    <CopilotPanel
      ref={copilot}
      selected={selected}
      list={list}
      chatId={chatId}
      messages={messages}
      failed={failed}
      onRetry={retry}
      feedback={feedback}
      mode={mode}
      open={chatOpen}
      visibleOnMobile={mobileView === 'chat'}
      busy={pending !== null}
      pending={pending?.caseId === caseId && pending?.chatId === chatId ? pending : null}
      announce={announce}
      error={error}
      onMode={setMode}
      onAsk={ask}
      onOpenChat={id => caseId && goChat(caseId, id)}
      onDeleteChat={chat => { remember(); setDeletingChat(chat) }}
      savedLaws={new Set(laws.map(lawKey))}
      onCitation={openCitation}
      onAddLaw={addLaw}
      onVote={vote}
      onOpenCases={() => setCaseMenu(true)}
      onClose={() => { dismissChat(); setMobileView('documents') }}
      onCreateCase={() => { dismissChat(); setMobileView('documents'); setShowNewCase(true) }}
    />
    {auditEvents && <AuditDialog events={auditEvents} onClose={dismissAudit} />}
    {deleting && <DeleteDialog what="caso" title={`nº ${deleting.number} · ${deleting.title}`} busy={busy === 'delete'} onConfirm={deleteCase} onClose={dismissDelete}>
      Isso apaga de vez os documentos, as perguntas, as leis salvas e o perfil deste caso, para todos que têm acesso. Não dá para desfazer.
    </DeleteDialog>}
    {deletingDocument && <DeleteDialog what="documento" title={deletingDocument.name} busy={busy === 'delete-document'} onConfirm={deleteDocument} onClose={dismissDelete}>
      Isso apaga de vez o arquivo, todas as versões e o texto usado nas buscas. As respostas e os trechos já citados nos chats continuam; para apagá-los, exclua também o chat. Não dá para desfazer.
    </DeleteDialog>}
    {deletingAccount && <DeleteAccountDialog token={token} onDeleted={onLogout} onClose={dismissDelete} />}
    {deletingChat && <DeleteDialog what="chat" title={deletingChat.title} busy={busy === 'delete-chat'} onConfirm={deleteChat} onClose={dismissDelete}>
      Isso apaga de vez as perguntas, as respostas e as citações deste chat. Os documentos e as leis salvas do caso continuam. Não dá para desfazer.
    </DeleteDialog>}
  </div>
}
