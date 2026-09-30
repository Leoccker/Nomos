import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { Workspace } from './workspace'
import { SkipLink, useTitle } from './a11y'
import '@fontsource-variable/literata'
import '@fontsource/ibm-plex-sans/400.css'
import '@fontsource/ibm-plex-sans/600.css'
import '@fontsource/ibm-plex-sans/700.css'
import '@fontsource/ibm-plex-mono/400.css'
import './style.css'
import './workspace.css'

type Norm = 'cf' | 'adct'
type Article = {
  norm: Norm
  urn: string
  article_ref: string
  heading_path: string
  source_version_id: number
  content_sha256: string
  source_status: 'texto_consolidado' | 'revogado'
  excerpt: string
}
type Detail = Article & { text: string; source_url: string; source_sha256: string }

const normLabel: Record<Norm, string> = {
  cf: 'Constituição Federal',
  adct: 'ADCT',
}

async function readJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  if (!response.ok) throw new Error(`Não foi possível consultar o corpus (HTTP ${response.status}).`)
  return response.json() as Promise<T>
}

async function loadArticles(norm: Norm, signal: AbortSignal): Promise<Article[]> {
  const items: Article[] = []
  for (let offset = 0; ; offset += 200) {
    const page = await readJson<Article[]>(`/api/v1/corpus/articles?norm=${norm}&limit=200&offset=${offset}`, signal)
    items.push(...page)
    if (page.length < 200) return items
  }
}

// Incisos, parágrafos e alíneas ganham recuo pendente.
const hangs = (line: string) => /^(§|Parágrafo único|[IVXLC]+\s*[-–—]|[a-z]\))/.test(line)

function sectionName(article: Article): string {
  const parts = article.heading_path.split(' › ')
  const title = parts.filter(part => /^TÍTULO\b/i.test(part)).at(-1)
  const chapter = parts.filter(part => /^CAPÍTULO\b/i.test(part)).at(-1)
  return [title, chapter].filter(Boolean).join(' · ')
    || (article.norm === 'adct' ? 'Disposições transitórias' : 'Disposições gerais')
}

const goArticle = (norm: Norm, ref: string) => { location.hash = `/lei/${norm}/${encodeURIComponent(ref)}` }

function Corpus({ norm, selectedRef, onWorkspace, onLogout }: { norm: Norm; selectedRef: string; onWorkspace: () => void; onLogout: () => void }) {
  const [articles, setArticles] = useState<Article[]>([])
  const [results, setResults] = useState<Article[] | null>(null)
  const [detail, setDetail] = useState<Detail | null>(null)
  const [query, setQuery] = useState('')
  const [search, setSearch] = useState('')
  const [loadingList, setLoadingList] = useState(true)
  const [loadingDetail, setLoadingDetail] = useState(true)
  const [searching, setSearching] = useState(false)
  const [error, setError] = useState('')
  const [validation, setValidation] = useState('')
  const [retry, setRetry] = useState(0)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [outlineOpen, setOutlineOpen] = useState(false)
  const readerRef = useRef<HTMLElement>(null)
  useTitle(detail ? `Art. ${detail.article_ref} · ${detail.norm.toUpperCase()} · Nomos` : `${normLabel[norm]} · Nomos`)
  useEffect(() => { readerRef.current?.scrollTo({ top: 0 }) }, [norm, selectedRef])

  useEffect(() => {
    const controller = new AbortController()
    setLoadingList(true)
    setError('')
    setArticles([])
    loadArticles(norm, controller.signal)
      .then(setArticles)
      .catch((cause: Error) => { if (cause.name !== 'AbortError') setError(cause.message) })
      .finally(() => { if (!controller.signal.aborted) setLoadingList(false) })
    return () => controller.abort()
  }, [norm, retry])

  useEffect(() => {
    const controller = new AbortController()
    setLoadingDetail(true)
    setDetail(null)
    readJson<Detail>(`/api/v1/corpus/articles/${encodeURIComponent(selectedRef)}?norm=${norm}`, controller.signal)
      .then(setDetail)
      .catch((cause: Error) => { if (cause.name !== 'AbortError' && !cause.message.includes('404')) setError(cause.message) })
      .finally(() => { if (!controller.signal.aborted) setLoadingDetail(false) })
    return () => controller.abort()
  }, [norm, selectedRef, retry])

  useEffect(() => {
    if (!search) { setResults(null); return }
    const controller = new AbortController()
    setSearching(true)
    setError('')
    readJson<Article[]>(`/api/v1/corpus/search?q=${encodeURIComponent(search)}&norm=${norm}&limit=50`, controller.signal)
      .then(setResults)
      .catch((cause: Error) => { if (cause.name !== 'AbortError') setError(cause.message) })
      .finally(() => { if (!controller.signal.aborted) setSearching(false) })
    return () => controller.abort()
  }, [norm, search, retry])

  function chooseNorm(next: Norm) {
    goArticle(next, '1')
    setQuery('')
    setSearch('')
    setResults(null)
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

  const position = articles.findIndex(article => article.article_ref === selectedRef)
  const previous = position > 0 ? articles[position - 1] : undefined
  const next = position >= 0 ? articles[position + 1] : undefined
  const visible = results ?? articles
  const groups = visible.reduce<{ label: string; items: Article[] }[]>((acc, article) => {
    const label = results ? 'Resultados da busca' : sectionName(article)
    const last = acc[acc.length - 1]
    if (last?.label === label) last.items.push(article)
    else acc.push({ label, items: [article] })
    return acc
  }, [])

  const outline = <>
    <div className="outline-top">
      <span className="outline-eyebrow">CORPUS PÚBLICO</span>
      <h2>{normLabel[norm]}</h2>
      <p>{norm === 'cf' ? 'CF/1988' : 'Ato das Disposições Constitucionais Transitórias'}</p>
    </div>
    {search && <button className="clear-search" onClick={() => { setSearch(''); setQuery('') }}>← Voltar a todos os artigos</button>}
    {loadingList && !results ? <div className="outline-skeleton" aria-label="Carregando lista de artigos"><i /><i /><i /><i /><i /></div>
      : searching ? <p className="outline-message">Buscando no texto…</p>
      : visible.length === 0 ? <p className="outline-message">{search ? 'Nenhum artigo encontrado.' : 'O corpus ainda não está disponível.'}</p>
      : <nav aria-label="Artigos da norma">
        {groups.map((group, index) => <div className="article-group" key={`${group.label}-${index}`}>
          <h3>{group.label}</h3>
          {group.items.map(article => <button
            key={article.urn}
            className={`article-link ${selectedRef === article.article_ref ? 'is-selected' : ''}`}
            onClick={() => openArticle(article)}
            aria-current={selectedRef === article.article_ref ? 'page' : undefined}
          >
            <span>Art. {article.article_ref}</span>
            {article.source_status === 'revogado' && <small>Revogado</small>}
            {results && <em>{article.excerpt}</em>}
          </button>)}
        </div>)}
      </nav>}
  </>

  return <div className="app-shell">
    <SkipLink />
    {drawerOpen && <button className="drawer-backdrop" aria-label="Fechar navegação" onClick={() => setDrawerOpen(false)} />}
    <aside className={`sidebar ${drawerOpen ? 'is-open' : ''}`} aria-label="Navegação principal">
      <div className="brand-block">
        <div className="brand-mark">N</div>
        <div className="brand-copy"><strong>Nomos</strong><span>Copiloto Jurídico</span></div>
        <button className="sidebar-close" onClick={() => setDrawerOpen(false)} aria-label="Fechar menu">×</button>
      </div>
      <div className="side-section-label">BIBLIOTECA JURÍDICA</div>
      <button className="side-link" onClick={onWorkspace}><span className="side-icon" aria-hidden="true">⌂</span><span className="side-text">Meus casos</span></button>
      <button className={`side-link ${norm === 'cf' ? 'active' : ''}`} aria-current={norm === 'cf' ? 'page' : undefined} onClick={() => chooseNorm('cf')}>
        <span className="side-icon" aria-hidden="true">§</span><span className="side-text">Constituição Federal</span>
      </button>
      <button className={`side-link ${norm === 'adct' ? 'active' : ''}`} aria-current={norm === 'adct' ? 'page' : undefined} onClick={() => chooseNorm('adct')}>
        <span className="side-icon" aria-hidden="true">⌁</span><span className="side-text">ADCT</span>
      </button>
      <div className="sidebar-spacer" />
      <div className="sidebar-foot"><span className="sidebar-foot-icon" aria-hidden="true">⚖</span><span>Corpus público<br /><small>Texto consolidado do Planalto</small></span><button onClick={onLogout} className="logout-link">Sair</button></div>
    </aside>

    <div className="mobile-bar">
      <button className="menu-toggle" onClick={() => setDrawerOpen(true)} aria-label="Abrir navegação"><span aria-hidden="true">☰</span></button>
      <span className="mobile-logo">N</span>
      <span className="mobile-title">Nomos <small>{normLabel[norm]}</small></span>
      <button className="mobile-outline" onClick={() => setOutlineOpen(true)}>Artigos</button>
    </div>

    <main className="main-pane" id="main" tabIndex={-1}>
      <header className="workspace-header">
        <div className="breadcrumbs"><span>Biblioteca jurídica</span><span className="crumb-divider">/</span><strong>{normLabel[norm]}</strong></div>
        <div className="workspace-title-row">
          <div>
            <span className="section-overline">CONSULTA À LEGISLAÇÃO</span>
            <h1>{norm === 'cf' ? 'Constituição Federal' : 'Disposições Transitórias'}</h1>
            <p>Texto integral, navegação por artigo e busca no corpus oficial.</p>
          </div>
          <span className="scope-badge"><span aria-hidden="true">◇</span>&nbsp; CF/1988 + ADCT</span>
        </div>
        <div className="header-tabs"><span>Legislação</span></div>
      </header>

      <div className="law-layout">
        <aside className={`law-outline ${outlineOpen ? 'is-open' : ''}`} aria-label="Índice da legislação">
          <button className="outline-close" onClick={() => setOutlineOpen(false)} aria-label="Fechar índice">×</button>
          {outline}
        </aside>
        {outlineOpen && <button className="outline-backdrop" onClick={() => setOutlineOpen(false)} aria-label="Fechar índice" />}
        <section className="reader" ref={readerRef} aria-label="Texto da legislação">
          <div className="reader-intro">
            <span className="reader-kicker">{norm === 'cf' ? 'CONSTITUIÇÃO DA REPÚBLICA FEDERATIVA DO BRASIL DE 1988' : 'ATO DAS DISPOSIÇÕES CONSTITUCIONAIS TRANSITÓRIAS'}</span>
            <h2>Texto integral <span>— navegação por título / capítulo / artigo</span></h2>
            <form className="law-search" onSubmit={submitSearch} role="search">
              <label htmlFor="law-query">Buscar no texto integral de {norm === 'cf' ? 'CF/1988' : 'ADCT'}</label>
              <div className="search-field"><span aria-hidden="true">⌕</span><input id="law-query" value={query} onChange={event => setQuery(event.target.value)} placeholder="Ex.: dignidade da pessoa humana" aria-invalid={Boolean(validation)} aria-describedby={validation ? 'law-query-error' : undefined} /><button type="submit">Buscar</button></div>
              {validation && <p id="law-query-error" className="field-error" role="alert">{validation}</p>}
              <p className="result-count" role="status">{results && !searching ? <>{results.length} {results.length === 1 ? 'resultado' : 'resultados'}{' '}<button type="button" className="result-open" onClick={() => setOutlineOpen(true)}>Ver lista</button></> : ''}</p>
              <p>Busca textual em {normLabel[norm]}. Artigos revogados não aparecem nos resultados.</p>
            </form>
          </div>
          {error && <div className="error-card" role="alert"><strong>Não foi possível carregar a consulta.</strong><p>{error}</p><button onClick={() => { setError(''); setRetry(count => count + 1) }}>Tentar novamente</button></div>}
          <p className="visually-hidden" role="status">{detail && !loadingDetail ? `Art. ${detail.article_ref} carregado` : ''}</p>
          <div className="reader-content">
            {loadingDetail ? <div className="reader-skeleton" aria-label="Carregando artigo"><i /><i /><i /><i /><i /></div>
              : detail ? <>
                <div className="article-location">{detail.heading_path}</div>
                <div className="document-card">
                  <div className="document-heading"><h3>Art. {detail.article_ref}</h3><span className={`status-pill ${detail.source_status === 'revogado' ? 'revoked' : ''}`}>{detail.source_status === 'revogado' ? 'Revogado' : 'Texto consolidado'}</span></div>
                  <div className="legal-text">{detail.text.split('\n').filter(line => line.trim()).map((line, index) => <p key={index} className={hangs(line) ? 'hang' : undefined}>{line}</p>)}</div>
                  <div className="document-bottom"><span>Fonte: Planalto</span><span>Versão #{detail.source_version_id}</span></div>
                </div>
                <nav className="article-nav" aria-label="Artigo anterior e seguinte">
                  {previous ? <button onClick={() => goArticle(norm, previous.article_ref)}>‹ Art. {previous.article_ref}</button> : <span />}
                  {next ? <button onClick={() => goArticle(norm, next.article_ref)}>Art. {next.article_ref} ›</button> : <span />}
                </nav>
                <details className="source-details"><summary>Origem e identificação deste artigo</summary>
                  <p>Referência: {detail.norm === 'cf' ? 'CF/1988' : 'ADCT'}, Art. {detail.article_ref} · versão #{detail.source_version_id}</p>
                  <p>URN: <code>{detail.urn}</code></p>
                  <p>SHA-256 do conteúdo: <code>{detail.content_sha256}</code></p>
                  <p>SHA-256 da fonte: <code>{detail.source_sha256}</code></p>
                  <a href={detail.source_url} target="_blank" rel="noreferrer">Abrir texto no Planalto ↗</a>
                </details>
                <div className="temporal-note">“Texto consolidado” descreve o arquivo consultado; não confirma a vigência do artigo em uma data específica nem traz redações históricas.</div>
              </> : <div className="empty-card"><span>§</span><h3>Selecione um artigo</h3><p>Use o índice para navegar pelo texto da Constituição e do ADCT.</p></div>}
          </div>
        </section>
      </div>
    </main>

  </div>
}

const dec = (value = '') => { try { return decodeURIComponent(value) } catch { return value } }

function useHash() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const update = () => setHash(location.hash)
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return hash
}

function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem('nomos_token') || '')
  const lastCase = useRef('')
  const [, route, first, second] = useHash().split('/').map(dec)
  if (route === 'casos' && first) lastCase.current = first
  function login(value: string) { sessionStorage.setItem('nomos_token', value); setToken(value) }
  function logout() {
    if (token) fetch('/api/v1/auth/logout', { method: 'POST', headers: { Authorization: `Bearer ${token}` } }).catch(() => undefined)
    sessionStorage.removeItem('nomos_token'); setToken(''); location.hash = ''
  }
  if (!token) return <Login onLogin={login} />
  return route === 'lei'
    ? <Corpus norm={first === 'adct' ? 'adct' : 'cf'} selectedRef={second || '1'} onWorkspace={() => { location.hash = `/casos/${lastCase.current}` }} onLogout={logout} />
    : <Workspace token={token} caseId={route === 'casos' && first ? first : null} onSelectCase={id => { location.hash = `/casos/${id}` }} onCorpus={() => goArticle('cf', '1')} onLogout={logout} />
}

function Login({ onLogin }: { onLogin: (token: string) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useTitle('Entrar · Nomos')
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try {
      const response = await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }) })
      if (!response.ok) throw new Error('E-mail ou senha inválidos.')
      const result = await response.json() as { access_token: string }
      onLogin(result.access_token)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Falha no acesso.') }
    finally { setBusy(false) }
  }
  return <main className="login-screen"><form className="login-card" onSubmit={submit}>
    <div className="login-brand"><span className="brand-mark">N</span><div><strong>Nomos</strong><small>Copiloto Jurídico</small></div></div>
    <span className="section-overline">ACESSO AO ESPAÇO DE TRABALHO</span><h1>Entrar</h1>
    <p>Consulte a Constituição e trabalhe em casos privados com fontes rastreáveis.</p>
    <label>E-mail<input type="email" autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)} /></label>
    <label>Senha<input type="password" autoComplete="current-password" required value={password} onChange={event => setPassword(event.target.value)} /></label>
    {error && <p role="alert" className="login-error">{error}</p>}
    <button type="submit" disabled={busy}>{busy ? 'Entrando…' : 'Entrar no Nomos'}</button>
    <small>O acesso é criado pelo administrador do ambiente.</small>
  </form></main>
}

createRoot(document.getElementById('root')!).render(<App />)
