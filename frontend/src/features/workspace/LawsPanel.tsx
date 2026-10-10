import { useRef } from 'react'
import { normLabel } from '../../lib/labels'
import type { CaseLaw } from '../../lib/types'

type Props = { laws: CaseLaw[]; onOpen: (law: CaseLaw) => void; onRemove: (law: CaseLaw) => void }

export function LawsPanel({ laws, onOpen, onRemove }: Props) {
  const section = useRef<HTMLElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)

  function remove(law: CaseLaw, index: number) {
    const opens = section.current?.querySelectorAll<HTMLElement>('[data-open]')
    ;(opens?.[index + 1] ?? opens?.[index - 1] ?? heading.current)?.focus()
    onRemove(law)
  }

  return <section ref={section} aria-label="Leis aplicáveis do caso">
    <div className="mb-[13px] flex items-center justify-between">
      <h2 ref={heading} tabIndex={-1} className="text-14 text-navy-dark">Leis aplicáveis</h2>
      <span className="text-12 text-muted">{laws.length} {laws.length === 1 ? 'artigo' : 'artigos'}</span>
    </div>
    {laws.length === 0
      ? <p className="mx-0.5 my-3 text-12 leading-[1.6] text-muted">Nenhuma lei salva ainda. No copiloto, abra o menu ⋯ de uma fonte da legislação e escolha “Adicionar às leis aplicáveis”.</p>
      : <ul className="flex flex-col gap-2">{laws.map((law, index) => <li key={law.urn} className="relative min-w-0">
        <button data-open className="flex min-h-[62px] w-full flex-col gap-[3px] rounded-md border border-border bg-surface-2 py-3 pr-20 pl-3.5 text-left hover:border-navy" onClick={() => onOpen(law)}>
          <strong className="text-12 text-navy-dark">{normLabel[law.norm]} · Art. {law.article_ref}{law.source_status === 'revogado' && <span className="ml-2 rounded-lg bg-amber-bg px-2 py-0.5 text-amber">Revogado</span>}</strong>
          <small className="text-12 wrap-anywhere text-muted">{law.heading_path}</small>
          <small className="line-clamp-2 text-12 leading-[1.5] wrap-anywhere text-muted">{law.excerpt}</small>
        </button>
        <button className="absolute top-2 right-2 min-h-6 rounded-md border border-border-strong bg-white px-2 py-[5px] text-12 text-muted hover:text-red" aria-label={`Remover ${normLabel[law.norm]} Art. ${law.article_ref} das leis aplicáveis`} onClick={() => remove(law, index)}>Remover</button>
      </li>)}</ul>}
  </section>
}
