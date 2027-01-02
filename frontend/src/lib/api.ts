import type { Article, Message, Norm } from './types'

export async function readJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  if (!response.ok) throw new Error(`Não foi possível consultar o corpus (HTTP ${response.status}).`)
  return response.json() as Promise<T>
}

// A lista não muda durante a sessão; só a falha não fica guardada, para dar para tentar de novo.
let norms: Promise<Norm[]> | null = null
export const loadNorms = () => norms ??= readJson<Norm[]>('/api/v1/corpus/norms').catch(cause => { norms = null; throw cause })

export async function loadArticles(norm: string, signal: AbortSignal): Promise<Article[]> {
  const items: Article[] = []
  for (let offset = 0; ; offset += 1000) {
    const page = await readJson<Article[]>(`/api/v1/corpus/articles?norm=${encodeURIComponent(norm)}&limit=1000&offset=${offset}`, signal)
    items.push(...page)
    if (page.length < 1000) return items
  }
}

export async function request<T>(token: string, path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { ...options, headers: { Authorization: `Bearer ${token}`, ...options.headers } })
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null
    throw new Error(typeof body?.detail === 'string' ? body.detail : `Falha na operação (HTTP ${response.status}).`)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const json = (value: unknown): RequestInit => ({ headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(value) })

export async function login(email: string, password: string, remember: boolean): Promise<string> {
  const response = await fetch('/api/v1/auth/login', { method: 'POST', ...json({ email, password, remember }) })
  if (response.status === 429) throw new Error('Muitas tentativas. Aguarde 15 minutos e tente de novo.')
  if (!response.ok) throw new Error('E-mail ou senha inválidos.')
  return (await response.json() as { access_token: string }).access_token
}

export async function sessionEnded(token: string): Promise<boolean> {
  // Só o 401 encerra: servidor fora do ar não pode apagar um login lembrado.
  const response = await fetch('/api/v1/auth/me', { headers: { Authorization: `Bearer ${token}` } }).catch(() => null)
  return response?.status === 401
}

export function logout(token: string) {
  fetch('/api/v1/auth/logout', { method: 'POST', headers: { Authorization: `Bearer ${token}` } }).catch(() => undefined)
}

export async function deleteAccount(token: string, password: string): Promise<void> {
  const response = await fetch('/api/v1/auth/delete-account', { method: 'POST', ...json({ password }), headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' } })
  if (response.status === 429) throw new Error('Muitas tentativas. Aguarde 15 minutos e tente de novo.')
  if (response.status === 403) throw new Error('Senha incorreta.')
  if (!response.ok) throw new Error('Não foi possível excluir a conta por completo. Tente de novo.')
}

export async function streamQuestion(token: string, caseId: string, payload: unknown, onProgress: (phase: string) => void, signal: AbortSignal): Promise<Omit<Message, 'question'>> {
  const response = await fetch(`/api/v1/cases/${caseId}/chat/stream`, {
    method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal,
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

const mediaTypes: Record<string, string> = {
  pdf: 'application/pdf',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  txt: 'text/plain',
}
export const mediaType = (name: string): string | null => mediaTypes[name.split('.').pop()?.toLowerCase() ?? ''] ?? null
