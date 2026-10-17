import { useEffect, useRef, useState } from 'react'
import { Modal } from '../../components/Modal'
import { json, request } from '../../lib/api'
import { matchCases } from '../../lib/caseSearch'
import { articleLines, normShort } from '../../lib/labels'
import type { ArticleDetail, Case, CaseLaw } from '../../lib/types'

type Props = { token: string; detail: ArticleDetail; fragment?: number; onClose: () => void }

export function AddToCaseDialog({ token, detail, fragment, onClose }: Props) {
  const [cases, setCases] = useState<Case[] | null>(null)
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [added, setAdded] = useState<{ item: Case; created: boolean } | null>(null)
  const link = useRef<HTMLAnchorElement>(null)
  const article = `${normShort[detail.norm]}, Art. ${detail.article_ref}`
  const line = fragment === undefined ? '' : articleLines(detail.text)[fragment]?.trim() ?? ''
  const visible = matchCases(cases ?? [], query)

  useEffect(() => {
    let live = true
    request<Case[]>(token, '/api/v1/cases?with_client=true')
      .then(items => { if (live) setCases(items) }, failure => { if (live) setError((failure as Error).message) })
    return () => { live = false }
  }, [token])
  useEffect(() => { if (added) link.current?.focus() }, [added])

  async function add(item: Case) {
    setBusy(true); setError('')
    try {
      const law = await request<CaseLaw & { created: boolean }>(token, `/api/v1/cases/${item.id}/laws`,
        { method: 'POST', ...json({ source_version_id: detail.source_version_id, fragment }) })
      setAdded({ item, created: law.created })
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const caseName = (item: Case) => `nº ${item.number} · ${item.title}`
  const done = added && (line ? `${article}: trecho registrado no caso ${caseName(added.item)}.`
    : added.created ? `${article} adicionado ao caso ${caseName(added.item)}.`
    : `${article} já estava no caso ${caseName(added.item)}.`)
  // Uma única região viva, já montada, anuncia a contagem e depois a confirmação.
  const status = done || (cases ? `${visible.length} ${visible.length === 1 ? 'caso encontrado' : 'casos encontrados'}` : '')

  return <Modal id="add-case-title" overline="LEIS APLICÁVEIS" title="Adicionar a um caso" width="w-[min(calc(100%-30px),620px)]" describedBy="add-case-target" onClose={onClose}>
    <div id="add-case-target" className="my-3 text-14 leading-[1.6]">
      <strong>{article}</strong>
      {line && <p className="mt-1.5 border-l-3 border-border-strong pl-3 font-serif text-muted">{line}<span className="mt-1 block font-sans text-12">O trecho vai para a nota do artigo no caso.</span></p>}
    </div>
    <p role="status" className={done ? 'mt-4 text-14 font-semibold text-navy' : 'sr-only'}>{status}</p>

    {added ? <form method="dialog" className="mt-4 mb-1 flex flex-wrap gap-2.5">
      <a ref={link} className="inline-flex min-h-11 items-center rounded-md bg-navy px-4 text-14 font-semibold text-white" href={`#/casos/${added.item.id}/leis`}>Abrir leis do caso</a>
      <button className="min-h-11 rounded-md border border-border-strong px-4 text-14 font-semibold text-navy">Continuar lendo</button>
    </form> : <>
      <label className="mb-1.5 block text-12 font-bold text-navy-2" htmlFor="add-case-search">Buscar por nº, título ou cliente</label>
      <input
        data-autofocus id="add-case-search" type="search" value={query} onChange={event => setQuery(event.target.value)}
        className="min-h-11 w-full rounded-md border border-border-strong bg-surface px-3 text-14"
        placeholder="Ex.: 12, despejo, Maria"
      />
      {error && <p role="alert" className="mt-3 text-14 text-red">{error}</p>}
      {!cases ? !error && <p className="my-4 text-14 text-muted">Carregando casos…</p>
        : !visible.length ? <p className="my-4 text-14 text-muted">{cases.length ? 'Nenhum caso encontrado.' : 'Você ainda não tem casos.'}</p>
        : <ul className="my-3 max-h-[45vh] overflow-auto">{visible.map(item => {
          // Somente leitura continua focável (aria-disabled) para o motivo ser lido pelo teclado.
          const readOnly = item.can_edit === false
          return <li key={item.id} className="border-t border-border">
            <button
              className="flex min-h-11 w-full flex-col items-start gap-0.5 px-2 py-2.5 text-left hover:bg-blue-bg disabled:opacity-60 aria-disabled:cursor-not-allowed aria-disabled:opacity-60 aria-disabled:hover:bg-transparent"
              disabled={busy}
              aria-disabled={readOnly || undefined}
              onClick={() => { if (!readOnly) add(item) }}
            >
              <span className="text-14 font-semibold text-navy">{caseName(item)}</span>
              <span className="text-12 text-muted">
                {item.client_name ? `Cliente: ${item.client_name}` : 'Sem cliente informado'}
                {readOnly && ' · somente leitura, você não pode editar este caso'}
              </span>
            </button>
          </li>
        })}</ul>}
    </>}
  </Modal>
}
