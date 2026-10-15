import { useState, type FormEvent } from 'react'

type Props = { busy: boolean; onCreate: (title: string, confidential: boolean) => Promise<boolean>; onCancel?: () => void }

const button = 'rounded-md px-3.5 py-[11px] text-12 font-bold'

export function NewCaseForm({ busy, onCreate, onCancel }: Props) {
  const [title, setTitle] = useState('')
  const [confidential, setConfidential] = useState(true)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (await onCreate(title, confidential)) setTitle('')
  }

  return <form className="rounded-md border border-border bg-surface px-5 py-[18px]" onSubmit={submit}>
    <h2 className="mb-3 text-16 text-navy">Novo caso</h2>
    <div className="flex flex-wrap items-center gap-2.5">
      <label className="sr-only" htmlFor="case-title">Nome do caso</label>
      <input className="min-w-[180px] flex-1 rounded-md border border-border-strong bg-white p-[11px] max-mobile:basis-full" id="case-title" required maxLength={180} placeholder="Nome do caso" value={title} onChange={event => setTitle(event.target.value)} />
      <label className="flex items-center gap-[5px] text-12 whitespace-nowrap text-muted"><input type="checkbox" checked={confidential} onChange={event => setConfidential(event.target.checked)} /> Confidencial</label>
      <button className={`${button} bg-navy text-white`} type="submit" disabled={busy}>Criar caso</button>
      {onCancel && <button className={`${button} bg-track text-muted`} type="button" onClick={onCancel}>Cancelar</button>}
    </div>
    <p className="mt-2.5 text-12 leading-[1.5] text-muted">{confidential
      ? 'Confidencial: perguntas e documentos vão ao Google só para a busca; a IA não gera respostas, o copiloto mostra apenas trechos encontrados.'
      : 'Normal: perguntas e documentos são enviados ao Google (Gemini) para busca e geração das respostas.'}</p>
  </form>
}
