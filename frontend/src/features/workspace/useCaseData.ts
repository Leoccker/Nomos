import { useEffect, useRef, useState } from 'react'
import { goChat } from '../../hooks/useHash'
import { request } from '../../lib/api'
import type { Case, CaseDocument, CaseLaw, Chat, Message } from '../../lib/types'

// Casos do usuário e documentos/chats/leis do caso aberto, com documentos atualizados a cada 5 s enquanto algum estiver em processamento.
export function useCaseData(token: string, requestedId: string | null, requestedChat: string | null, onError: (message: string) => void) {
  const [cases, setCases] = useState<Case[]>([])
  const [documents, setDocuments] = useState<CaseDocument[]>([])
  const [laws, setLaws] = useState<CaseLaw[]>([])
  // Chats e mensagens guardam de quem são: ao trocar de caso ou de chat, os antigos nunca aparecem no novo.
  // items null = ainda não carregou, ou falhou (failed traz o motivo).
  const [saved, setSaved] = useState<{ caseId: string | null; items: Chat[] | null; failed?: string }>({ caseId: null, items: null })
  const [conversation, setConversation] = useState<{ chatId: string | null; items: Message[] | null; failed?: string }>({ chatId: null, items: [] })
  const [attempt, setAttempt] = useState(0)
  const [uploads, setUploads] = useState(0)
  const caseId = (cases.find(item => item.id === requestedId) ?? cases[0])?.id ?? null
  const list = saved.caseId === caseId ? saved : { items: null, failed: undefined }
  // null = chat novo, que só passa a existir com a primeira resposta. Sem chat no endereço, abre o mais recente.
  const chatId = requestedChat === 'novo' ? null
    : list.items ? (list.items.find(item => item.id === requestedChat) ?? list.items[0])?.id ?? null
    : requestedId === caseId ? requestedChat : null
  // Enquanto a lista não diz qual chat abrir, não há onde perguntar: messages fica nulo, como num chat que não carregou.
  const undecided = requestedChat !== 'novo' && !chatId && !list.items
  const shown = undecided ? list : conversation.chatId === chatId ? conversation : null
  const messages = undecided ? null : conversation.chatId === chatId ? conversation.items : null
  // Respostas que chegam depois de trocar de caso ou de chat são comparadas com este ref.
  const active = useRef<{ caseId: string | null; chatId: string | null }>({ caseId: null, chatId: null })
  active.current = { caseId, chatId }
  // Ao sair da tela, uma resposta atrasada não pode mais navegar.
  useEffect(() => () => { active.current = { caseId: null, chatId: null } }, [])

  useEffect(() => {
    request<Case[]>(token, '/api/v1/cases').then(setCases).catch(cause => onError(cause.message))
  }, [token])

  useEffect(() => {
    setDocuments([]); setLaws([])
    if (!caseId) return
    let current = true
    request<CaseLaw[]>(token, `/api/v1/cases/${caseId}/laws`).then(items => { if (current) setLaws(items) }).catch(cause => { if (current) onError(cause.message) })
    return () => { current = false }
  }, [caseId, token])

  useEffect(() => {
    if (!caseId) return
    let current = true
    // Só para de consultar depois de uma resposta sem nada em processamento; uma falha tenta de novo.
    let settled = false
    const load = () => request<CaseDocument[]>(token, `/api/v1/cases/${caseId}/documents`).then(items => {
      if (!current) return
      setDocuments(items)
      settled = !items.some(item => ['queued', 'processing'].includes(item.latest_processing_status ?? 'queued'))
    })
    load().catch(cause => { if (current) onError(cause.message) })
    const interval = window.setInterval(() => { if (!settled) load().catch(() => undefined) }, 5000)
    return () => { current = false; window.clearInterval(interval) }
  }, [caseId, token, uploads])

  useEffect(() => {
    if (!caseId || list.items) return
    let current = true
    setSaved({ caseId, items: null })
    request<Chat[]>(token, `/api/v1/cases/${caseId}/chat`)
      .then(items => { if (current) setSaved({ caseId, items }) })
      .catch(cause => { if (current) setSaved({ caseId, items: null, failed: (cause as Error).message }) })
    return () => { current = false }
  }, [caseId, token, attempt])

  // Fixa no endereço o chat escolhido por padrão, para outro chat atualizado não tomar o lugar dele.
  useEffect(() => {
    if (caseId && chatId && requestedChat !== chatId) goChat(caseId, chatId, true)
  }, [caseId, chatId, requestedChat])

  useEffect(() => {
    if (conversation.chatId === chatId && conversation.items) return
    if (!caseId || !chatId) return setConversation({ chatId, items: [] })
    setConversation({ chatId, items: null })
    // Só preenche se o chat ainda for este e nada o tiver preenchido antes.
    const settle = (value: { items: Message[] | null; failed?: string }) =>
      setConversation(current => current.chatId === chatId && !current.items ? { chatId, ...value } : current)
    request<Message[]>(token, `/api/v1/cases/${caseId}/chat/${chatId}`)
      .then(items => settle({ items: items.reverse() }))
      .catch(cause => settle({ items: null, failed: (cause as Error).message }))
  }, [caseId, chatId, token, attempt])

  const isActive = (id: string | null, chat?: string | null) => active.current.caseId === id && (chat === undefined || active.current.chatId === chat)
  const setChats = (id: string, change: (items: Chat[]) => Chat[]) => setSaved(current => current.caseId === id && current.items ? { caseId: id, items: change(current.items) } : current)
  const refreshDocuments = () => setUploads(value => value + 1)

  return { cases, setCases, caseId, documents, list, setChats, chatId, messages, failed: shown?.failed, setConversation, retry: () => setAttempt(value => value + 1), laws, setLaws, isActive, refreshDocuments }
}
