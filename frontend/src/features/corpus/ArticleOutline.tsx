import { useEffect, useRef } from 'react'
import { Skeleton } from '../../components/Skeleton'
import { itemName, revokedLabel, sectionName } from '../../lib/labels'
import type { Article, Norm } from '../../lib/types'

type Props = {
  norm: Norm
  articles: Article[]
  results: Article[] | null
  selectedRef: string
  search: string
  loading: boolean
  searching: boolean
  open: boolean
  onClose: () => void
  onClearSearch: () => void
  onOpen: (article: Article) => void
}

function groupArticles(visible: Article[], isSearch: boolean) {
  return visible.reduce<{ label: string; items: Article[] }[]>((acc, article) => {
    const label = isSearch ? 'Resultados da busca' : sectionName(article)
    const last = acc[acc.length - 1]
    if (last?.label === label) last.items.push(article)
    else acc.push({ label, items: [article] })
    return acc
  }, [])
}

function ArticleLink({ article, selected, withExcerpt, onOpen }: { article: Article; selected: boolean; withExcerpt: boolean; onOpen: () => void }) {
  return <button
    className={`my-px w-full min-h-[38px] rounded-sm p-2 text-left text-14 max-tablet:min-h-11
      ${withExcerpt ? 'block' : 'flex items-center justify-between gap-1'}
      ${selected ? 'bg-blue-bg font-bold text-navy-dark' : 'text-ink hover:bg-[#f4f0e8]'}`}
    onClick={onOpen}
    aria-current={selected ? 'page' : undefined}
  >
    <span>{itemName(article)}</span>
    {article.source_status === 'revogado' && <small className="text-12 text-red">{revokedLabel(article)}</small>}
    {withExcerpt && <em className="mt-[5px] line-clamp-2 text-12 text-muted not-italic">{article.excerpt}</em>}
  </button>
}

export function ArticleOutline({ norm, articles, results, selectedRef, search, loading, searching, open, onClose, onClearSearch, onOpen }: Props) {
  const visible = results ?? articles
  const panel = useRef<HTMLElement>(null)
  // Leis com milhares de artigos: leva o índice até o artigo aberto por link, busca ou "seguinte".
  useEffect(() => {
    const box = panel.current?.getBoundingClientRect()
    const link = panel.current?.querySelector('[aria-current="page"]')?.getBoundingClientRect()
    if (box && link && (link.top < box.top || link.bottom > box.bottom)) panel.current!.scrollTop += link.top - box.top - box.height / 3
  }, [selectedRef, visible])
  const message = 'my-3.5 p-2 text-14 leading-normal text-muted'
  return <>
    <aside
      ref={panel}
      className={`min-h-0 overflow-y-auto border-r border-border bg-surface px-3 py-[18px]
        max-tablet:drawer max-tablet:absolute max-tablet:inset-y-0 max-tablet:left-0 max-tablet:z-25 max-tablet:w-[min(84vw,320px)] max-tablet:shadow-[8px_0_20px_rgba(0,0,0,.08)]
        ${open ? 'max-tablet:delay-0' : 'max-tablet:invisible max-tablet:-translate-x-[102%]'}`}
      aria-label="Índice da legislação"
    >
      <button className="absolute top-2 right-2 hidden size-10 text-20 text-muted max-tablet:block" onClick={onClose} aria-label="Fechar índice">×</button>
      <div className="px-1">
        <span className="text-12 font-bold tracking-[.09em] text-navy-2">CORPUS PÚBLICO</span>
        <h2 className="mt-1.5 mb-0.5 text-14">{norm.title}</h2>
        <p className="mb-[17px] text-12 leading-[1.45] text-muted">{norm.name}</p>
      </div>
      {search && <button className="mb-[13px] p-1 text-left text-12 font-semibold text-navy-2 max-tablet:min-h-11" onClick={onClearSearch}>← Voltar à lista completa</button>}
      {loading && !results ? <Skeleton variant="list" label="Carregando lista" />
        : searching ? <p className={message}>Buscando no texto…</p>
        : visible.length === 0 ? <p className={message}>{search ? 'Nada encontrado.' : 'O corpus ainda não está disponível.'}</p>
        : <nav aria-label="Itens da norma">
          {groupArticles(visible, Boolean(results)).map((group, index) => <div className="mb-4" key={`${group.label}-${index}`}>
            <h3 className="mx-[5px] mb-1.5 text-12 leading-[1.4] tracking-[.04em] text-muted uppercase">{group.label}</h3>
            {group.items.map(article => <ArticleLink
              key={article.urn}
              article={article}
              selected={selectedRef === article.article_ref}
              withExcerpt={Boolean(results)}
              onOpen={() => onOpen(article)}
            />)}
          </div>)}
        </nav>}
    </aside>
    {open && <button className="absolute inset-0 z-24 hidden bg-[rgba(11,23,40,.3)] max-tablet:block" onClick={onClose} aria-label="Fechar índice" />}
  </>
}
