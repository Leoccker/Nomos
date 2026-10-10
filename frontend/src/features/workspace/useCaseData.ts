import { useEffect, useRef, useState } from 'react'
import { request } from '../../lib/api'
import type { Case, CaseDocument, CaseLaw, Message } from '../../lib/types'

// Casos do usuário e documentos/mensagens/leis do caso aberto, com documentos atualizados a cada 5 s.
export function useCaseData(token: string, requestedId: string | null, onError: (message: string) => void) {
  const [cases, setCases] = useState<Case[]>([])
  const [documents, setDocuments] = useState<CaseDocument[]>([])
  const [messages, setMessages] = useState<Message[]>([])
  const [laws, setLaws] = useState<CaseLaw[]>([])
  const caseId = (cases.find(item => item.id === requestedId) ?? cases[0])?.id ?? null
  // Respostas que chegam depois de trocar de caso são descartadas comparando com este ref.
  const activeCase = useRef<string | null>(null)
  activeCase.current = caseId

  useEffect(() => {
    request<Case[]>(token, '/api/v1/cases').then(setCases).catch(cause => onError(cause.message))
  }, [token])

  useEffect(() => {
    setDocuments([]); setMessages([]); setLaws([])
    if (!caseId) return
    let active = true
    const documentsPath = `/api/v1/cases/${caseId}/documents`
    Promise.all([
      request<CaseDocument[]>(token, documentsPath),
      request<Message[]>(token, `/api/v1/cases/${caseId}/chat`),
    ]).then(([docs, chat]) => { if (active) { setDocuments(docs); setMessages([...chat].reverse()) } })
      .catch(cause => { if (active) onError(cause.message) })
    request<CaseLaw[]>(token, `/api/v1/cases/${caseId}/laws`).then(items => { if (active) setLaws(items) })
      .catch(cause => { if (active) onError(cause.message) })
    const interval = window.setInterval(() => {
      request<CaseDocument[]>(token, documentsPath).then(items => { if (active) setDocuments(items) }).catch(() => undefined)
    }, 5000)
    return () => { active = false; window.clearInterval(interval) }
  }, [caseId, token])

  const isActive = (id: string | null) => activeCase.current === id
  const refreshDocuments = async (id: string) => {
    const items = await request<CaseDocument[]>(token, `/api/v1/cases/${id}/documents`)
    if (isActive(id)) setDocuments(items)
  }

  return { cases, setCases, caseId, documents, messages, setMessages, laws, setLaws, isActive, refreshDocuments }
}
