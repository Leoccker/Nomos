import { useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { loadNorms, readJson } from '../../lib/api'
import { lawKey } from '../../lib/citations'
import { itemName, revokedLabel } from '../../lib/labels'
import { parseLawQuery } from '../../lib/lawQuery'
import type { Article, CaseLaw } from '../../lib/types'

type Props = { laws: CaseLaw[]; onAdd: (article: Article) => void; onClose: () => void }

async function findArticle(ref: string, norm: string): Promise<Article[]> {
  try { return [await readJson<Article>(`/api/v1/corpus/articles/${encodeURIComponent(ref)}?norm=${encodeURIComponent(norm)}`)] }
  catch (cause) { if ((cause as Error).message.includes('HTTP 404')) return []; throw cause }
}

export function LawPicker({ laws, onAdd, onClose }: Props) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<Article[] | null>(null)
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const latest = useRef(0)
  const saved = new Set(laws.map(lawKey))

  async function search(event: FormEvent) {
    event.preventDefault()
    const term = query.trim()
    if (term.length < 2) { setMessage('Digite ao menos 2 caracteres.'); return }
    const run = ++latest.current
    setMessage(''); setLoading(true)
    try {
      const norms = await loadNorms()
      const { ref, norm } = parseLawQuery(term, norms)
      const found = ref
        ? (await Promise.all((norm ? [norm] : norms.filter(item => (item.unit === 'Art.') !== /^s[úu]mula/i.test(term)).map(item => item.key)).map(item => findArticle(ref, item)))).flat()
        : await readJson<Article[]>(`/api/v1/corpus/search?q=${encodeURIComponent(term)}&norm=all&limit=20`)
      if (run === latest.current) setResults(found)
    } catch (cause) {
      if (run === latest.current) { setResults(null); setMessage((cause as Error).message) }
    } finally { if (run === latest.current) setLoading(false) }
  }

  const keys = (event: KeyboardEvent) => { if (event.key === 'Escape') { event.stopPropagation(); onClose() } }

  return <div className="mb-3 rounded-md border border-border bg-surface-2 p-3" onKeyDown={keys}>
    <form role="search" className="flex flex-col gap-2" onSubmit={search}>
      <label className="text-12 text-navy-dark" htmlFor="law-query">Pesquisar por artigo, súmula ou tema</label>
      <div className="flex gap-2">
        <input id="law-query" autoFocus value={query} onChange={event => setQuery(event.target.value)} maxLength={200} placeholder="Ex.: art. 5º, XI · súmula 7 do STJ · habeas corpus" className="min-h-8 min-w-0 flex-1 rounded-md border border-border-strong bg-white px-2 text-12" />
        <button type="submit" className="min-h-6 rounded-md border border-border-strong bg-white px-2 text-12 text-navy-dark">Buscar</button>
        <button type="button" className="min-h-6 rounded-md border border-border-strong bg-white px-2 text-12 text-muted" onClick={onClose}>Fechar</button>
      </div>
      {message && <p role="alert" className="text-12 text-red">{message}</p>}
    </form>
    {loading && <p className="mt-2 text-12 text-muted">Buscando…</p>}
    {!loading && results && <>
      <p role="status" className="mt-2 text-12 text-muted">{results.length ? `${results.length} ${results.length === 1 ? 'resultado' : 'resultados'}` : 'Nada encontrado.'}</p>
      <ul className="mt-2 flex flex-col gap-2">{results.map(article => {
        const isSaved = saved.has(lawKey(article))
        return <li key={article.urn} className="flex min-w-0 items-start gap-2 rounded-md border border-border bg-white p-2.5">
          <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
            <strong className="text-12 text-navy-dark">{article.norm_label} · {itemName(article)}{article.source_status === 'revogado' && <span className="ml-2 rounded-lg bg-amber-bg px-2 py-0.5 text-amber">{revokedLabel(article)}</span>}</strong>
            <small className="text-12 wrap-anywhere text-muted">{article.heading_path}</small>
            <small className="line-clamp-2 text-12 leading-[1.5] wrap-anywhere text-muted">{article.excerpt}</small>
          </div>
          <button type="button" aria-disabled={isSaved} aria-label={`${isSaved ? 'Adicionada' : 'Adicionar'}: ${article.norm_label} ${itemName(article)}`} className="min-h-6 shrink-0 rounded-md border border-border-strong bg-white px-2 text-12 text-navy-dark aria-disabled:text-muted" onClick={() => { if (!isSaved) onAdd(article) }}>{isSaved ? 'Adicionada ✓' : 'Adicionar'}</button>
        </li>
      })}</ul>
    </>}
  </div>
}
