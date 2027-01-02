import { useRef, useState } from 'react'
import type { Article, CaseLaw } from '../../lib/types'
import { periodLabel } from '../../lib/labels'
import { LawPicker } from './LawPicker'

type Props = {
  laws: CaseLaw[]
  onOpen: (law: CaseLaw) => void
  onRemove: (law: CaseLaw) => void
  onOpenCurrent: (law: CaseLaw) => void
  onSaveNote: (law: CaseLaw, note: string) => Promise<boolean>
  onAdd: (article: Article) => void
}

const action = 'min-h-6 rounded-md border border-border-strong bg-white px-2 py-[5px] text-12 text-muted'

export function LawsPanel({ laws, onOpen, onRemove, onOpenCurrent, onSaveNote, onAdd }: Props) {
  const section = useRef<HTMLElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const adder = useRef<HTMLButtonElement>(null)
  const [picking, setPicking] = useState(false)
  const [editing, setEditing] = useState<string | null>(null)
  const [draft, setDraft] = useState('')

  function remove(law: CaseLaw, index: number) {
    const opens = section.current?.querySelectorAll<HTMLElement>('[data-open]')
    ;(opens?.[index + 1] ?? opens?.[index - 1] ?? heading.current)?.focus()
    onRemove(law)
  }

  function closeEditor(law: CaseLaw) {
    setEditing(null)
    requestAnimationFrame(() => section.current?.querySelector<HTMLElement>(`[data-edit="${law.urn}"]`)?.focus())
  }

  async function save(law: CaseLaw) {
    if (await onSaveNote(law, draft)) closeEditor(law)
  }

  function closePicker() { setPicking(false); adder.current?.focus() }

  return <section ref={section} aria-label="Leis aplicáveis do caso">
    <div className="mb-[13px] flex items-center justify-between gap-2">
      <h2 ref={heading} tabIndex={-1} className="text-14 text-navy-dark">Leis aplicáveis</h2>
      <span className="flex items-center gap-2">
        <span className="text-12 text-muted">{laws.length} {laws.length === 1 ? 'artigo' : 'artigos'}</span>
        <button ref={adder} type="button" aria-expanded={picking} className={action} onClick={() => setPicking(!picking)}>Adicionar leis</button>
      </span>
    </div>
    {picking && <LawPicker laws={laws} onAdd={onAdd} onClose={closePicker} />}
    {laws.length === 0
      ? <p className="mx-0.5 my-3 text-12 leading-[1.6] text-muted">Nenhuma lei salva ainda. Use “Adicionar leis” ou, no copiloto, abra o menu ⋯ de uma fonte da legislação e escolha “Adicionar às leis aplicáveis”.</p>
      : <ul className="flex flex-col gap-2">{laws.map((law, index) => {
        const name = `${law.norm_label} Art. ${law.article_ref}`
        return <li key={law.urn} className="min-w-0 rounded-md border border-border bg-surface-2">
          <button data-open className="flex min-h-[62px] w-full flex-col gap-[3px] rounded-md py-3 pr-3.5 pl-3.5 text-left hover:bg-paper" onClick={() => onOpen(law)}>
            <strong className="text-12 text-navy-dark">{law.norm_label} · Art. {law.article_ref}{law.source_status === 'revogado' && <span className="ml-2 rounded-lg bg-amber-bg px-2 py-0.5 text-amber">Revogado</span>}</strong>
            <small className="text-12 wrap-anywhere text-muted">{law.heading_path}</small>
            <small className="line-clamp-2 text-12 leading-[1.5] wrap-anywhere text-muted">{law.excerpt}</small>
            {law.note && <small className="text-12 leading-[1.5] whitespace-pre-wrap wrap-anywhere text-navy-dark">Nota: {law.note}</small>}
          </button>
          {law.text_changed && <p className="mx-3.5 mb-1 w-fit rounded-lg bg-amber-bg px-2 py-0.5 text-12 text-amber">{law.valid_to ? `Redação antiga, de ${periodLabel(law)}` : law.current_version_id === null ? 'Artigo fora da versão atual do corpus' : 'Texto mudou desde que foi salvo'}</p>}
          {editing === law.urn && <form className="mx-3.5 mb-2 flex flex-col gap-2" onSubmit={event => { event.preventDefault(); save(law) }} onKeyDown={event => { if (event.key === 'Escape') { event.stopPropagation(); closeEditor(law) } }}>
            <label className="text-12 text-navy-dark" htmlFor={`note-${law.urn}`}>Nota sobre este artigo</label>
            <textarea id={`note-${law.urn}`} autoFocus maxLength={2000} rows={3} value={draft} onChange={event => setDraft(event.target.value)} className="rounded-md border border-border-strong bg-white p-2 text-12" />
            <div className="flex gap-2">
              <button type="submit" className={`${action} text-navy-dark`}>Salvar</button>
              <button type="button" className={action} onClick={() => closeEditor(law)}>Cancelar</button>
            </div>
          </form>}
          <div className="flex flex-wrap gap-2 px-3.5 pb-3">
            <button data-edit={law.urn} className={`${action} hover:text-navy-dark`} aria-label={`${law.note ? 'Editar' : 'Adicionar'} nota de ${name}`} onClick={() => { setDraft(law.note); setEditing(law.urn) }}>{law.note ? 'Editar nota' : 'Adicionar nota'}</button>
            {law.text_changed && law.current_version_id !== null && <button className={`${action} hover:text-navy-dark`} aria-label={`Ver texto atual de ${name}`} onClick={() => onOpenCurrent(law)}>Ver texto atual</button>}
            <button className={`${action} hover:text-red`} aria-label={`Remover ${name} das leis aplicáveis`} onClick={() => remove(law, index)}>Remover</button>
          </div>
        </li>
      })}</ul>}
  </section>
}
