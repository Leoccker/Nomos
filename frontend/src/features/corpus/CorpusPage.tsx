import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ErrorCard } from '../../components/ErrorCard'
import { Overline } from '../../components/Overline'
import { Skeleton } from '../../components/Skeleton'
import { SkipLink } from '../../components/SkipLink'
import { useTitle } from '../../hooks/a11y'
import { goArticle } from '../../hooks/useHash'
import { itemName } from '../../lib/labels'
import type { Article } from '../../lib/types'
import { AddToCaseDialog } from './AddToCaseDialog'
import { ArticleOutline } from './ArticleOutline'
import { ArticleEmpty, ArticleView } from './ArticleView'
import { CorpusSidebar } from './CorpusSidebar'
import { LawSearch } from './LawSearch'
import { useCorpus } from './useCorpus'

type Props = { token: string; norm: string; selectedRef: string; onWorkspace: () => void; onLogout: () => void }

export function CorpusPage({ token, norm, selectedRef, onWorkspace, onLogout }: Props) {
  const [query, setQuery] = useState('')
  const [search, setSearch] = useState('')
  const [validation, setValidation] = useState('')
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [outlineOpen, setOutlineOpen] = useState(false)
  const readerRef = useRef<HTMLElement>(null)
  // Trecho escolhido no "+": undefined é o artigo inteiro; null fecha o diálogo.
  const [adding, setAdding] = useState<{ fragment?: number } | null>(null)
  const opener = useRef<HTMLElement | null>(null)
  const { norms, articles, results, detail, loadingList, loadingDetail, searching, error, setError, reload, openVersion } = useCorpus(norm, selectedRef, search)
  // Nome neutro enquanto a lista carrega ou se a norma do endereço não existe.
  const current = norms.find(item => item.key === norm) ?? { key: norm, label: 'Legislação', unit: 'Art.', title: 'Legislação', name: 'Legislação', aliases: [], unchecked_since: null }
  const isLaw = current.unit === 'Art.'
  useTitle(detail ? `${itemName(detail)} · ${detail.norm_label} · Nomos` : `${current.title} · Nomos`)
  useEffect(() => { readerRef.current?.scrollTo({ top: 0 }) }, [norm, selectedRef, detail?.source_version_id])

  function chooseNorm(next: string) {
    goArticle(next, '1')
    setQuery('')
    setSearch('')
    setValidation('')
    setDrawerOpen(false)
    setOutlineOpen(false)
  }

  function openArticle(article: Article) {
    goArticle(norm, article.article_ref)
    setOutlineOpen(false)
    setDrawerOpen(false)
  }

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const next = query.trim()
    if (next.length === 1) { setValidation('Digite pelo menos dois caracteres para buscar.'); return }
    setValidation('')
    setError('')
    setSearch(next)
  }

  function openAdd(fragment?: number) {
    opener.current = document.activeElement as HTMLElement | null
    setAdding({ fragment })
  }

  function closeAdd() {
    setAdding(null)
    opener.current?.focus()
  }

  const position = articles.findIndex(article => article.article_ref === selectedRef)
  const previous = position > 0 ? articles[position - 1] : undefined
  const next = position >= 0 ? articles[position + 1] : undefined

  return <div className="grid h-screen min-h-[580px] grid-cols-[284px_minmax(0,1fr)] overflow-hidden bg-paper max-desktop:grid-cols-[64px_minmax(0,1fr)] max-tablet:min-h-0 max-tablet:grid-cols-[minmax(0,1fr)] max-tablet:grid-rows-[56px_minmax(0,1fr)]">
    <SkipLink />
    <CorpusSidebar norms={norms} norm={norm} open={drawerOpen} onClose={() => setDrawerOpen(false)} onChooseNorm={chooseNorm} onWorkspace={onWorkspace} onLogout={onLogout} />

    <div className="focus-on-dark row-start-1 hidden items-center gap-[9px] bg-navy-dark px-2.5 text-white max-tablet:flex">
      <button className="inline-grid h-11 w-10 place-items-center text-20 text-white" onClick={() => setDrawerOpen(true)} aria-label="Abrir navegação"><span aria-hidden="true">☰</span></button>
      <span className="grid size-[27px] place-items-center rounded-md bg-white text-14 font-bold text-navy-dark">N</span>
      <span className="flex flex-1 flex-col text-14 leading-[1.2] font-semibold">Nomos <small className="text-12 font-normal text-on-dark-muted">{current.title}</small></span>
      <button className="min-h-11 rounded-lg border border-[#55708e] bg-[#263d5b] px-2.5 py-[7px] text-12 text-white" onClick={() => setOutlineOpen(true)}>{isLaw ? 'Artigos' : 'Súmulas'}</button>
    </div>

    <main className="flex min-w-0 flex-col overflow-hidden max-tablet:row-start-2" id="main" tabIndex={-1}>
      <header className="flex-none border-b border-border bg-paper px-7 pt-6 max-tablet:px-5 max-tablet:pt-3.5 max-phone:px-3.5 max-phone:pt-3">
        <div className="mb-5 flex items-center gap-2 text-14 text-muted max-tablet:mb-2 max-phone:mb-[7px] max-phone:text-12">
          <span>Biblioteca jurídica</span><span className="text-[#999]">/</span><strong className="font-semibold text-ink">{current.title}</strong>
        </div>
        <div className="flex items-center justify-between gap-5">
          <div>
            <Overline>{isLaw ? 'CONSULTA À LEGISLAÇÃO' : 'CONSULTA À JURISPRUDÊNCIA'}</Overline>
            <h1 className="mt-[3px] mb-[5px] text-28 leading-[1.2] max-tablet:text-20">{current.title}</h1>
            <p className="text-14 text-muted max-tablet:text-12">{isLaw ? 'Texto integral, navegação por artigo e busca no corpus oficial.' : `Enunciados publicados pelo ${current.label}, com busca por tema.`}</p>
          </div>
          <span className="inline-flex items-center rounded-lg bg-blue-bg px-[11px] py-1.5 text-12 font-semibold whitespace-nowrap text-blue-tag max-phone:hidden"><span aria-hidden="true">◇</span>&nbsp; {current.label}</span>
        </div>
        <div className="mt-[23px] flex h-10 gap-6 max-tablet:mt-3 max-tablet:h-[34px] max-phone:mt-2.5 max-phone:h-8">
          <span className="inline-flex items-center border-b-3 border-navy px-0.5 text-14 font-bold text-navy">{isLaw ? 'Legislação' : 'Jurisprudência'}</span>
        </div>
      </header>

      <div className="grid min-h-0 flex-1 grid-cols-[236px_minmax(0,1fr)] max-tablet:relative max-tablet:grid-cols-[minmax(0,1fr)]">
        <ArticleOutline
          norm={current}
          articles={articles}
          results={results}
          selectedRef={selectedRef}
          search={search}
          loading={loadingList}
          searching={searching}
          open={outlineOpen}
          onClose={() => setOutlineOpen(false)}
          onClearSearch={() => { setSearch(''); setQuery('') }}
          onOpen={openArticle}
        />
        <section className="min-h-0 min-w-0 overflow-y-auto px-[clamp(20px,3vw,44px)] pt-[25px] pb-[50px] max-tablet:px-6 max-tablet:pt-5 max-tablet:pb-10 max-phone:px-3.5 max-phone:pt-[18px] max-phone:pb-[30px]" ref={readerRef} aria-label="Texto da legislação">
          <div>
            <span className="text-12 font-semibold tracking-[.04em] text-muted uppercase">{current.name}</span>
            <h2 className="mt-1 mb-5 text-16 leading-[1.4] max-phone:mb-4 max-phone:text-14">Texto integral <span className="font-normal max-phone:block">— navegação por {isLaw ? 'título / capítulo / artigo' : 'número'}</span></h2>
            <LawSearch norm={current} query={query} validation={validation} results={results} searching={searching} onQuery={setQuery} onSubmit={submitSearch} onShowResults={() => setOutlineOpen(true)} />
          </div>
          {current.unchecked_since && <p className="mb-[18px] rounded-md bg-amber-bg px-3 py-2 text-12 leading-normal text-amber">Desde {current.unchecked_since.split('-').reverse().join('/')} não foi possível atualizar este texto pelo Planalto. Ele pode estar desatualizado: confira a fonte antes de usar.</p>}
          {!isLaw && <p className="mb-[18px] rounded-md bg-amber-bg px-3 py-2 text-12 leading-normal text-amber">As súmulas não se atualizam sozinhas: confira no {current.label} se há súmula nova, revista ou cancelada.</p>}
          {error && <ErrorCard className="mb-[18px]" title="Não foi possível carregar a consulta." message={error} action="Tentar novamente" onAction={reload} />}
          <p className="sr-only" role="status">{detail && !loadingDetail ? `${itemName(detail)} carregado` : ''}</p>
          <div>
            {loadingDetail ? <Skeleton variant="reader" label="Carregando texto" />
              : detail ? <ArticleView detail={detail} previous={previous} next={next} onGo={ref => goArticle(norm, ref)} onAdd={openAdd} onVersion={openVersion} />
              : <ArticleEmpty />}
          </div>
        </section>
      </div>
    </main>
    {adding && detail && <AddToCaseDialog token={token} detail={detail} fragment={adding.fragment} onClose={closeAdd} />}
  </div>
}
