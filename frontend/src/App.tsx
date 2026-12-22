import { useRef, useState } from 'react'
import { CorpusPage } from './features/corpus/CorpusPage'
import { WorkspacePage } from './features/workspace/WorkspacePage'
import { decode, goArticle, goCase, useHash } from './hooks/useHash'
import { logout as endSession } from './lib/api'
import { LoginPage } from './pages/LoginPage'

export function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem('nomos_token') || '')
  const lastCase = useRef('')
  const hash = useHash()
  const [, route, first, second, third] = hash.split('/').map(decode)
  if (route === 'casos' && first) lastCase.current = hash

  function login(value: string) { sessionStorage.setItem('nomos_token', value); setToken(value) }
  function logout() {
    if (token) endSession(token)
    sessionStorage.removeItem('nomos_token'); setToken(''); location.hash = ''
  }

  if (!token) return <LoginPage onLogin={login} />
  return route === 'lei'
    ? <CorpusPage token={token} norm={first || 'cf'} selectedRef={second || '1'} onWorkspace={() => { location.hash = lastCase.current || '/casos' }} onLogout={logout} />
    : <WorkspacePage token={token} caseId={route === 'casos' && first ? first : null} section={route === 'casos' && (second === 'leis' || second === 'perfil') ? second : 'documentos'} requestedChat={route === 'casos' && third ? third : null} onSelectCase={goCase} onCorpus={() => goArticle('cf', '1')} onLogout={logout} />
}
