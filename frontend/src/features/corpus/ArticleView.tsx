import { hangs } from '../../lib/labels'
import type { Article, ArticleDetail, Norm } from '../../lib/types'

type Props = { detail: ArticleDetail; previous?: Article; next?: Article; onGo: (ref: string) => void }

const navButton = 'min-h-11 rounded-md border border-border-strong bg-surface px-3 py-2 font-semibold text-navy'
const shortName = (norm: Norm) => norm === 'cf' ? 'CF/1988' : 'ADCT'

export function ArticleView({ detail, previous, next, onGo }: Props) {
  const revoked = detail.source_status === 'revogado'
  return <>
    <div className="mb-2.5 text-12 leading-normal font-bold tracking-[.04em] text-navy-2 uppercase">{detail.heading_path}</div>
    <div className="rounded-md border border-border bg-surface px-7 py-6 shadow-[0_3px_10px_rgba(21,38,64,.04)] max-phone:px-4 max-phone:py-[17px]">
      <div className="mb-[13px] flex flex-wrap items-center gap-2.5">
        <h3 className="text-16">Art. {detail.article_ref}</h3>
        <span className={`rounded-lg px-2.5 py-1 text-12 font-bold ${revoked ? 'bg-red-bg text-red' : 'bg-blue-bg text-blue-tag'}`}>{revoked ? 'Revogado' : 'Texto consolidado'}</span>
      </div>
      <div className="font-serif text-16 leading-[1.75] wrap-anywhere text-ink max-phone:text-14">
        {detail.text.split('\n').filter(line => line.trim()).map((line, index) =>
          <p key={index} className={`mb-[.55em] ${hangs(line) ? 'pl-[2em] -indent-[2em]' : ''}`}>{line}</p>)}
      </div>
      <div className="mt-[22px] flex flex-wrap gap-[15px] border-t border-border pt-3 text-12 text-muted"><span>Fonte: Planalto</span><span>Versão #{detail.source_version_id}</span></div>
    </div>
    <nav className="mt-3.5 flex justify-between gap-2.5" aria-label="Artigo anterior e seguinte">
      {previous ? <button className={navButton} onClick={() => onGo(previous.article_ref)}>‹ Art. {previous.article_ref}</button> : <span />}
      {next ? <button className={navButton} onClick={() => onGo(next.article_ref)}>Art. {next.article_ref} ›</button> : <span />}
    </nav>
    <details className="mt-3.5 text-12 text-muted [&_code]:wrap-anywhere [&_p]:my-3">
      <summary className="min-h-6 cursor-pointer font-semibold">Origem e identificação deste artigo</summary>
      <p>Referência: {shortName(detail.norm)}, Art. {detail.article_ref} · versão #{detail.source_version_id}</p>
      <p>URN: <code>{detail.urn}</code></p>
      <p>SHA-256 do conteúdo: <code>{detail.content_sha256}</code></p>
      <p>SHA-256 da fonte: <code>{detail.source_sha256}</code></p>
      <a href={detail.source_url} target="_blank" rel="noreferrer">Abrir texto no Planalto ↗</a>
    </details>
    <div className="mx-0.5 my-[15px] text-12 leading-normal text-muted">“Texto consolidado” descreve o arquivo consultado; não confirma a vigência do artigo em uma data específica nem traz redações históricas.</div>
  </>
}

export function ArticleEmpty() {
  return <div className="rounded-md border border-border bg-surface px-5 py-10 text-center">
    <span className="font-serif text-28 text-navy-2">§</span>
    <h3 className="my-4 text-16">Selecione um artigo</h3>
    <p className="my-3.5 text-14 text-muted">Use o índice para navegar pelo texto da Constituição e do ADCT.</p>
  </div>
}
