import { useEffect, useState, type FormEvent } from 'react'
import { handleChatKeyDown } from '../../lib/chat-keyboard'
import type { ChatMode } from '../../lib/types'

export type Thinking = 'low' | 'medium' | 'high'
export type Question = { question: string; scope: string; mode: ChatMode; thinking?: Thinking; as_of?: string }
const THINKING_KEY = 'nomos_thinking'
const LEVELS: Thinking[] = ['low', 'medium', 'high']

// '' = no choice yet: the request omits the level and the server's NOMOS_LLM_THINKING applies.
function savedThinking(): Thinking | '' {
  try { const value = localStorage.getItem(THINKING_KEY); return LEVELS.includes(value as Thinking) ? value as Thinking : '' } catch { return '' }
}

type Props = { caseId: string; mode: ChatMode; busy: boolean; confidential: boolean; onAsk: (payload: Question) => Promise<boolean> }

export function AskForm({ caseId, mode, busy, confidential, onAsk }: Props) {
  const [question, setQuestion] = useState('')
  const [scope, setScope] = useState('all')
  const [thinking, setThinking] = useState<Thinking | ''>(savedThinking)
  const [asOf, setAsOf] = useState('')
  useEffect(() => { setQuestion(''); setAsOf('') }, [caseId])

  function chooseThinking(value: Thinking | '') {
    setThinking(value)
    try { if (value) localStorage.setItem(THINKING_KEY, value); else localStorage.removeItem(THINKING_KEY) } catch { /* sem armazenamento: vale só nesta sessão */ }
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const asked = question.trim()
    if (busy || asked.length < 3) return
    // A pergunta vai para o chat; se a consulta falhar, volta para o campo, salvo se já houver outro texto.
    setQuestion('')
    if (!(await onAsk({ question: asked, scope, mode, thinking: thinking || undefined, as_of: (scope !== 'case' && asOf) || undefined }))) setQuestion(current => current || asked)
  }

  return <form className="flex-none border-t border-border bg-surface px-[15px] pt-[13px] pb-[15px]" onSubmit={submit}>
    <label className="sr-only" htmlFor="question">{mode === 'pergunta' ? 'Pergunte sobre as fontes' : 'Descreva a situação'}</label>
    <textarea
      id="question"
      className="block max-h-40 w-full resize-y rounded-md border border-border-strong bg-surface-2 px-[11px] py-2.5 text-12 leading-normal text-ink"
      rows={3} required minLength={3} maxLength={2000}
      placeholder={mode === 'pergunta' ? 'Pergunte sobre a legislação ou o caso...' : 'Descreva a situação para localizar dispositivos...'}
      value={question}
      onChange={event => setQuestion(event.target.value)}
      onKeyDown={event => handleChatKeyDown(event, busy)}
    />
    <div className="mt-2 flex items-center gap-2">
      <label className="sr-only" htmlFor="scope">Fontes consultadas</label>
      <select id="scope" className="min-w-0 flex-1 rounded-sm border border-border-strong bg-white px-1.5 py-2 text-12 text-ink" value={scope} onChange={event => setScope(event.target.value)}>
        <option value="all">Todas as fontes</option>
        <option value="public">Legislação</option>
        <option value="case">Documentos do caso</option>
      </select>
      {!confidential && <>
      <label className="sr-only" htmlFor="thinking">Nível de raciocínio</label>
      <select id="thinking" className="flex-none rounded-sm border border-border-strong bg-white px-1.5 py-2 text-12 text-ink" value={thinking} onChange={event => chooseThinking(event.target.value as Thinking | '')} aria-describedby="thinking-cost">
        <option value="">Raciocínio padrão</option>
        <option value="low">Raciocínio baixo</option>
        <option value="medium">Raciocínio médio</option>
        <option value="high">Raciocínio alto</option>
      </select>
      </>}
      <button className="flex-none rounded-md bg-navy px-[13px] py-[9px] text-12 font-bold text-white disabled:opacity-60" disabled={busy} type="submit">Enviar</button>
    </div>
    {scope !== 'case' && <div className="mt-2 flex flex-wrap items-center gap-2 text-12 text-ink">
      <label htmlFor="as-of">Lei vigente em</label>
      <input id="as-of" type="date" min="1988-10-05" max="2100-12-31" className="rounded-sm border border-border-strong bg-white px-1.5 py-1.5 text-12 text-ink" value={asOf} onChange={event => setAsOf(event.target.value)} aria-describedby="as-of-help" />
      {asOf && <button type="button" className="min-h-6 px-1 font-semibold text-navy-2 underline" onClick={() => setAsOf('')}>Usar hoje</button>}
      <span id="as-of-help" className="text-muted">{asOf ? 'Redações antigas só da Constituição e do ADCT.' : 'Vazio: hoje, ou a data escrita na pergunta.'}</span>
    </div>}
    {!confidential && <p id="thinking-cost" className="mt-2 text-12 leading-normal text-muted">{thinking === 'high'
      ? 'Raciocínio alto analisa com mais cuidado, mas demora mais e consome a cota bem mais rápido.'
      : thinking === 'low' ? 'Raciocínio baixo responde mais rápido e gasta menos, mas pode errar em casos complexos.'
      : thinking === 'medium' ? 'Raciocínio médio equilibra qualidade, tempo e consumo da cota.'
      : 'Raciocínio padrão usa o nível configurado no servidor.'}</p>}
    <p className="mt-2 text-12 leading-normal text-muted">Enter envia · Shift+Enter quebra a linha. As evidências mostram a fonte e a versão consultada.</p>
  </form>
}
