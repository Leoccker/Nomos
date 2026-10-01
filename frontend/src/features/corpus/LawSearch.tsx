import type { FormEvent } from 'react'
import { normLabel } from '../../lib/labels'
import type { Article, Norm } from '../../lib/types'

type Props = {
  norm: Norm
  query: string
  validation: string
  results: Article[] | null
  searching: boolean
  onQuery: (value: string) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  onShowResults: () => void
}

export function LawSearch({ norm, query, validation, results, searching, onQuery, onSubmit, onShowResults }: Props) {
  const short = norm === 'cf' ? 'CF/1988' : 'ADCT'
  return <form onSubmit={onSubmit} role="search">
    <label className="mb-[7px] block text-12 font-semibold" htmlFor="law-query">Buscar no texto integral de {short}</label>
    <div className="flex min-h-[42px] max-w-[520px] items-center overflow-hidden rounded-md border border-border-strong bg-surface focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-navy-2 max-tablet:min-h-11">
      <span className="pr-2.5 pl-[13px] text-20 leading-none text-muted" aria-hidden="true">⌕</span>
      <input
        id="law-query"
        className="min-w-0 flex-1 bg-transparent px-0.5 py-[9px] text-14 text-ink focus-visible:outline-none"
        value={query}
        onChange={event => onQuery(event.target.value)}
        placeholder="Ex.: dignidade da pessoa humana"
        aria-invalid={Boolean(validation)}
        aria-describedby={validation ? 'law-query-error' : undefined}
      />
      <button className="self-stretch bg-navy px-[15px] text-14 font-semibold text-white hover:bg-navy-2 max-phone:px-[11px]" type="submit">Buscar</button>
    </div>
    {validation && <p id="law-query-error" className="mt-[7px] text-12 font-semibold leading-normal text-red" role="alert">{validation}</p>}
    <p className="text-12 leading-normal font-semibold text-navy not-empty:mt-[7px]" role="status">
      {results && !searching ? <>
        {results.length} {results.length === 1 ? 'resultado' : 'resultados'}{' '}
        <button type="button" className="hidden p-1 font-bold text-navy-2 underline max-tablet:inline" onClick={onShowResults}>Ver lista</button>
      </> : ''}
    </p>
    <p className="mt-[7px] mb-6 text-12 leading-normal text-muted">Busca textual em {normLabel[norm]}. Artigos revogados não aparecem nos resultados.</p>
  </form>
}
