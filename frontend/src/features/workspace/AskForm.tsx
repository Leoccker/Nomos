import { useEffect, useState, type FormEvent } from 'react'
import { handleChatKeyDown } from '../../lib/chat-keyboard'
import type { ChatMode } from '../../lib/types'

export type Question = { question: string; scope: string; mode: ChatMode }
type Props = { caseId: string; mode: ChatMode; busy: boolean; progress: string; onAsk: (payload: Question) => Promise<boolean> }

export function AskForm({ caseId, mode, busy, progress, onAsk }: Props) {
  const [question, setQuestion] = useState('')
  const [scope, setScope] = useState('all')
  useEffect(() => setQuestion(''), [caseId])

  async function submit(event: FormEvent) {
    event.preventDefault()
    const asked = question.trim()
    if (busy || asked.length < 3) return
    if (await onAsk({ question: asked, scope, mode })) setQuestion('')
  }

  return <form className="flex-none border-t border-border bg-surface px-[15px] pt-[13px] pb-[15px]" onSubmit={submit}>
    <label className="sr-only" htmlFor="question">{mode === 'pergunta' ? 'Pergunte sobre as fontes' : 'Descreva a situação'}</label>
    <textarea
      id="question"
      className="block max-h-40 w-full resize-y rounded-md border border-border-strong bg-surface-2 px-[11px] py-2.5 text-12 leading-normal text-ink"
      rows={3} required minLength={3} maxLength={2000}
      placeholder={mode === 'pergunta' ? 'Pergunte sobre a Constituição, o ADCT ou o caso...' : 'Descreva a situação para localizar dispositivos...'}
      value={question}
      onChange={event => setQuestion(event.target.value)}
      onKeyDown={event => handleChatKeyDown(event, busy)}
    />
    <div className="mt-2 flex items-center gap-2">
      <label className="sr-only" htmlFor="scope">Fontes consultadas</label>
      <select id="scope" className="min-w-0 flex-1 rounded-sm border border-border-strong bg-white px-1.5 py-2 text-12 text-ink" value={scope} onChange={event => setScope(event.target.value)}>
        <option value="all">Todas as fontes</option>
        <option value="public">Constituição e ADCT</option>
        <option value="case">Documentos do caso</option>
      </select>
      <button className="flex-none rounded-md bg-navy px-[13px] py-[9px] text-12 font-bold text-white disabled:opacity-60" disabled={busy} type="submit">{busy ? 'Buscando…' : 'Enviar'}</button>
    </div>
    {busy
      ? <p className="mt-2 text-12 leading-normal text-muted" role="status">{progress}. A resposta aparecerá após a verificação.</p>
      : <p className="mt-2 text-12 leading-normal text-muted">Enter envia · Shift+Enter quebra a linha. As evidências mostram a fonte e a versão consultada.</p>}
  </form>
}
