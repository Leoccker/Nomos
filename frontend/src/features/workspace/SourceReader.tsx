import { useEffect, useRef } from 'react'
import { Overline } from '../../components/Overline'
import { scrollBehavior, useEscape } from '../../hooks/a11y'
import { effectiveDateNotice, hasEffectiveDate } from '../../lib/labels'
import type { Reader } from '../../lib/types'

export function SourceReader({ reader, onClose }: { reader: Reader; onClose: () => void }) {
  const closeButton = useRef<HTMLButtonElement>(null)
  const highlight = useRef<HTMLElement>(null)
  const at = reader.excerpt ? reader.text.indexOf(reader.excerpt) : -1
  useEscape(true, onClose)
  useEffect(() => {
    closeButton.current?.focus()
    highlight.current?.scrollIntoView({ block: 'center', behavior: scrollBehavior() })
  }, [reader])

  return <section className="rounded-lg border border-border bg-surface-2 px-5 py-[18px]" aria-labelledby="reader-title">
    <header className="flex items-start justify-between gap-3 border-b border-border pb-3">
      <div><Overline>FONTE E VERSÃO</Overline><h2 id="reader-title" className="my-[5px] font-serif text-20 text-navy">{reader.title}</h2></div>
      <button className="text-28 text-muted" ref={closeButton} onClick={onClose} aria-label="Fechar fonte">×</button>
    </header>
    <p className="my-3 text-12 leading-[1.6] wrap-anywhere text-muted">{reader.meta}</p>
    {reader.source_url && hasEffectiveDate(reader.text) && <p className="mb-3 rounded-md bg-amber-bg px-3 py-2 text-12 leading-normal text-amber">{effectiveDateNotice}</p>}
    {reader.excerpt && at < 0 && <blockquote className="my-3.5 border-l-3 border-red bg-red-bg px-4 py-3 font-serif text-14 leading-[1.7] whitespace-pre-wrap">{reader.excerpt}</blockquote>}
    <div className="mb-3 max-h-[45vh] overflow-auto rounded-md border border-border bg-white p-4 font-serif text-14 leading-[1.7] wrap-anywhere whitespace-pre-wrap">
      {!reader.text ? 'Não há texto extraído para esta versão.'
        : at < 0 ? reader.text
        : <>{reader.text.slice(0, at)}<mark ref={highlight} className="rounded-sm bg-highlight py-px text-inherit">{reader.excerpt}</mark>{reader.text.slice(at + reader.excerpt.length)}</>}
    </div>
    {reader.source_url && <a className="text-12 font-bold" href={reader.source_url} target="_blank" rel="noreferrer">Abrir original no {reader.source_url.includes('stf.jus.br') ? 'STF' : 'Planalto'} ↗</a>}
  </section>
}
