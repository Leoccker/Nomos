import { normLabel } from '../../lib/labels'
import type { CaseLaw } from '../../lib/types'

type Props = { laws: CaseLaw[]; onOpen: (law: CaseLaw) => void }

export function LawsPanel({ laws, onOpen }: Props) {
  return <section aria-label="Leis aplicáveis do caso">
    <div className="mb-[13px] flex items-center justify-between">
      <h2 className="text-14 text-navy-dark">Leis aplicáveis</h2>
      <span className="text-12 text-muted">{laws.length} {laws.length === 1 ? 'artigo' : 'artigos'}</span>
    </div>
    {laws.length === 0
      ? <p className="mx-0.5 my-3 text-12 leading-[1.6] text-muted">Nenhuma lei salva ainda. No copiloto, abra o menu ⋯ de uma fonte da legislação e escolha “Adicionar às leis aplicáveis”.</p>
      : <ul className="flex flex-col gap-2">{laws.map(law => <li key={law.urn} className="min-w-0">
        <button className="flex min-h-[62px] w-full flex-col gap-[3px] rounded-md border border-border bg-surface-2 px-3.5 py-3 text-left hover:border-navy" onClick={() => onOpen(law)}>
          <strong className="text-12 text-navy-dark">{normLabel[law.norm]} · Art. {law.article_ref}{law.source_status === 'revogado' && <span className="ml-2 rounded-lg bg-amber-bg px-2 py-0.5 text-amber">Revogado</span>}</strong>
          <small className="text-12 wrap-anywhere text-muted">{law.heading_path}</small>
          <small className="line-clamp-2 text-12 leading-[1.5] wrap-anywhere text-muted">{law.excerpt}</small>
        </button>
      </li>)}</ul>}
  </section>
}
