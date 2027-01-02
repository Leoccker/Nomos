import { articleLines, effectiveDateNotice, hangs, hasEffectiveDate, itemName, periodLabel, revokedLabel, sourceLabel, sourceName } from '../../lib/labels'
import type { Article, ArticleDetail, ArticleVersion } from '../../lib/types'

type Props = { detail: ArticleDetail; previous?: Article; next?: Article; onGo: (ref: string) => void; onAdd: (fragment?: number) => void; onVersion: (id: number) => void }

const navButton = 'min-h-11 rounded-md border border-border-strong bg-surface px-3 py-2 font-semibold text-navy'
const addButton = 'inline-grid size-7 shrink-0 place-items-center rounded-md border border-border-strong bg-surface font-sans text-16 leading-none font-bold text-navy hover:bg-blue-bg max-tablet:size-11'

const versionStatus = (version: ArticleVersion) => version.legal_status === 'sem_vigencia' ? 'redação não confirmada'
  : version.legal_status === 'revogado' ? 'revogado' : sourceLabel(version)

export function ArticleView({ detail, previous, next, onGo, onAdd, onVersion }: Props) {
  const revoked = detail.source_status === 'revogado' || detail.legal_status === 'revogado'
  const old = detail.source_status === 'historico'
  const isArticle = detail.unit === 'Art.'
  const source = sourceName(detail)
  return <>
    <div className="mb-2.5 text-12 leading-normal font-bold tracking-[.04em] text-navy-2 uppercase">{detail.heading_path}</div>
    <div className="rounded-md border border-border bg-surface px-7 py-6 shadow-[0_3px_10px_rgba(21,38,64,.04)] max-phone:px-4 max-phone:py-[17px]">
      <div className="mb-[13px] flex flex-wrap items-center gap-2.5">
        <h3 className="text-16">{itemName(detail)}</h3>
        {detail.text && <button className={addButton} title="Adicionar a um caso" aria-label={`Adicionar ${detail.norm_label}, ${itemName(detail)}, a um caso`} onClick={() => onAdd()}><span aria-hidden="true">+</span></button>}
        <span className={`rounded-lg px-2.5 py-1 text-12 font-bold ${revoked ? 'bg-red-bg text-red' : old ? 'bg-amber-bg text-amber' : 'bg-blue-bg text-blue-tag'}`}>{revoked ? revokedLabel(detail) : old ? 'Redação antiga' : isArticle ? 'Texto consolidado' : 'Enunciado publicado'}</span>
      </div>
      {old && <p className="mb-3 rounded-md bg-amber-bg px-3 py-2 text-12 leading-normal text-amber">{revoked
        ? `O artigo esteve revogado de ${periodLabel(detail)}. Não é a situação atual.`
        : detail.text ? `Esta redação valeu de ${periodLabel(detail)}. Não é o texto atual.`
        : `De ${periodLabel(detail)}, a redação deste artigo não pôde ser confirmada. Consulte a fonte no Planalto.`}</p>}
      {hasEffectiveDate(detail.text) && <p className="mb-3 rounded-md bg-amber-bg px-3 py-2 text-12 leading-normal text-amber">{effectiveDateNotice}</p>}
      {detail.transition && <p className="mb-3 rounded-md bg-amber-bg px-3 py-2 text-12 leading-normal text-amber">Este artigo tem regra de transição: a redação abaixo ainda não vale por inteiro. Veja <a className="font-bold underline" href={`#/lei/${detail.transition.norm}/${detail.transition.article_ref}`}>{detail.transition.norm_label}, Art. {detail.transition.article_ref}</a>.</p>}
      <div className="font-serif text-16 leading-[1.75] wrap-anywhere text-ink max-phone:text-14">
        {articleLines(detail.text).map((line, index) => hangs(line)
          ? <div key={index} className="flex items-start gap-2">
            <p className="mb-[.55em] flex-1 pl-[2em] -indent-[2em]">{line}</p>
            <button className={addButton} title="Adicionar trecho a um caso" aria-label={`Adicionar a um caso o trecho: ${line.slice(0, 60)}`} onClick={() => onAdd(index)}><span aria-hidden="true">+</span></button>
          </div>
          : <p key={index} className="mb-[.55em]">{line}</p>)}
      </div>
      <div className="mt-[22px] flex flex-wrap gap-[15px] border-t border-border pt-3 text-12 text-muted"><span>Fonte: {source}</span><span>Versão #{detail.source_version_id}</span></div>
    </div>
    <nav className="mt-3.5 flex justify-between gap-2.5" aria-label="Anterior e seguinte">
      {previous ? <button className={navButton} onClick={() => onGo(previous.article_ref)}>‹ {itemName(previous)}</button> : <span />}
      {next ? <button className={navButton} onClick={() => onGo(next.article_ref)}>{itemName(next)} ›</button> : <span />}
    </nav>
    {detail.versions.length > 1 && <section className="mt-3.5 rounded-md border border-border bg-surface px-5 py-4" aria-labelledby="versions-title">
      <h4 id="versions-title" className="text-14">Redações deste artigo</h4>
      <ol className="mt-2 max-h-64 overflow-y-auto text-12">
        {[...detail.versions].reverse().map(version => <li key={version.source_version_id}>
          <button className="flex min-h-9 w-full flex-wrap items-center gap-x-2 rounded-sm px-2 py-1.5 text-left hover:bg-paper aria-[current]:bg-blue-bg" aria-current={version.source_version_id === detail.source_version_id || undefined} onClick={() => onVersion(version.source_version_id)}>
            <strong className="text-navy">{periodLabel(version)}</strong><span className="text-muted">{versionStatus(version)}</span>
          </button>
        </li>)}
      </ol>
    </section>}
    <details className="mt-3.5 text-12 text-muted [&_code]:wrap-anywhere [&_p]:my-3">
      <summary className="min-h-6 cursor-pointer font-semibold">Origem e identificação</summary>
      <p>Referência: {detail.norm_label}, {itemName(detail)} · versão #{detail.source_version_id}</p>
      <p>URN: <code>{detail.urn}</code></p>
      <p>SHA-256 do conteúdo: <code>{detail.content_sha256}</code></p>
      <p>SHA-256 da fonte: <code>{detail.source_sha256}</code></p>
      <a href={detail.source_url} target="_blank" rel="noreferrer">Abrir {isArticle ? 'texto no Planalto' : `lista de súmulas do ${source}`} ↗</a>
    </details>
    <div className="mx-0.5 my-[15px] text-12 leading-normal text-muted">{detail.versions.length
      ? 'As redações antigas vêm do texto riscado na página do Planalto, e as datas, da vigência de cada emenda. Confira a fonte antes de usar.'
      : isArticle ? '“Texto consolidado” descreve o arquivo consultado; não confirma a vigência do artigo em uma data específica nem traz redações históricas.'
      : `O enunciado e a situação são os publicados pelo ${source} na data da coleta. Os precedentes e os debates da súmula não estão no Nomos: consulte o ${source}.`}</div>
  </>
}

export function ArticleEmpty() {
  return <div className="rounded-md border border-border bg-surface px-5 py-10 text-center">
    <span className="font-serif text-28 text-navy-2">§</span>
    <h3 className="my-4 text-16">Selecione um artigo</h3>
    <p className="my-3.5 text-14 text-muted">Use o índice para navegar pelo texto da norma.</p>
  </div>
}
