import { useEffect, useRef, useState } from 'react'
import { Overline } from '../../components/Overline'
import { json, request } from '../../lib/api'
import { matchCases } from '../../lib/caseSearch'
import { articleLines } from '../../lib/labels'
import type { ArticleDetail, Case, CaseLaw } from '../../lib/types'

type Props = { token: string; detail: ArticleDetail; fragment?: number; onClose: () => void }

export function AddToCaseDialog({ token, detail, fragment, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [cases, setCases] = useState<Case[] | null>(null)
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [added, setAdded] = useState<{ item: Case; created: boolean } | null>(null)
  const article = `${detail.norm === 'cf' ? 'CF/1988' : 'ADCT'}, Art. ${detail.article_ref}`
  const line = fragment === undefined ? '' : articleLines(detail.text)[fragment]?.trim() ?? ''
  const visible = cases ? matchCases(cases, query) : []

  useEffect(() => { if (!dialog.current?.open) dialog.current?.showModal() }, [])
  // Fecha pelo dialog nativo: só fora do modal o foco pode voltar ao "+" que o abriu.
  const close = () => dialog.current?.close()
  useEffect(() => {
    let live = true
    request<Case[]>(token, '/api/v1/cases?with_client=true')
      .then(items => { if (live) setCases(items) }, (failure: Error) => { if (live) setError(failure.message) })
    return () => { live = false }
  }, [token])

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
  const done = added && (line ? `Trecho do ${article} registrado no caso ${caseName(added.item)}.`
    : added.created ? `${article} adicionado ao caso ${caseName(added.item)}.`
    : `${article} já estava no caso ${caseName(added.item)}.`)

  return <dialog
    ref={dialog}
    className="m-auto max-h-[calc(100vh-30px)] w-[min(calc(100%-30px),620px)] overflow-auto rounded-md bg-white p-0 text-ink shadow-[0_16px_60px_var(--color-shadow)] backdrop:bg-scrim"
    aria-labelledby="add-case-title"
    aria-describedby="add-case-target"
    onClose={onClose}
    onClick={event => { if (event.target === event.currentTarget) close() }}
  >
    <div className="p-[25px] max-mobile:p-4">
      <header className="flex items-start justify-between gap-3 border-b border-border pb-3">
        <div><Overline>LEIS APLICÁVEIS</Overline><h2 id="add-case-title" className="my-[5px] font-serif text-20 text-navy">Adicionar a um caso</h2></div>
        <button className="min-h-11 min-w-11 text-28 text-muted" onClick={close} aria-label="Fechar">×</button>
      </header>
      <div id="add-case-target" className="my-3 text-14 leading-[1.6]">
        <strong>{article}</strong>
        {line && <p className="mt-1.5 border-l-3 border-border-strong pl-3 font-serif text-muted">{line}<span className="mt-1 block font-sans text-12">O trecho vai para a nota do artigo no caso.</span></p>}
      </div>

      {done ? <div className="my-4">
        <p role="status" className="text-14 font-semibold text-navy">{done}</p>
        <div className="mt-4 flex flex-wrap gap-2.5">
          <a ref={link => link?.focus()} className="inline-flex min-h-11 items-center rounded-md bg-navy px-4 text-14 font-semibold text-white" href={`#/casos/${added.item.id}/leis`}>Abrir leis do caso</a>
          <button className="min-h-11 rounded-md border border-border-strong px-4 text-14 font-semibold text-navy" onClick={close}>Continuar lendo</button>
        </div>
      </div> : <>
        <label className="mb-1.5 block text-12 font-bold text-navy-2" htmlFor="add-case-search">Buscar por nº, título ou cliente</label>
        <input
          autoFocus id="add-case-search" type="search" value={query} onChange={event => setQuery(event.target.value)}
          className="min-h-11 w-full rounded-md border border-border-strong bg-surface px-3 text-14"
          placeholder="Ex.: 12, despejo, Maria"
        />
        {error && <p role="alert" className="mt-3 text-14 text-red">{error}</p>}
        <p className="sr-only" role="status">{cases ? `${visible.length} casos encontrados` : ''}</p>
        {!cases ? !error && <p className="my-4 text-14 text-muted">Carregando casos…</p>
          : !visible.length ? <p className="my-4 text-14 text-muted">{cases.length ? 'Nenhum caso encontrado.' : 'Você ainda não tem casos.'}</p>
          : <ul className="my-3 max-h-[45vh] overflow-auto">{visible.map(item => <li key={item.id} className="border-t border-border">
            <button
              className="flex min-h-11 w-full flex-col items-start gap-0.5 px-2 py-2.5 text-left hover:bg-blue-bg disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:bg-transparent"
              disabled={busy || item.can_edit === false}
              onClick={() => add(item)}
            >
              <span className="text-14 font-semibold text-navy">{caseName(item)}</span>
              <span className="text-12 text-muted">
                {item.client_name ? `Cliente: ${item.client_name}` : 'Sem cliente informado'}
                {item.can_edit === false && ' · somente leitura'}
              </span>
            </button>
          </li>)}</ul>}
      </>}
    </div>
  </dialog>
}
