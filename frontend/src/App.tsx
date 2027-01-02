import { useEffect, useRef, useState } from 'react'
import { CorpusPage } from './features/corpus/CorpusPage'
import { WorkspacePage } from './features/workspace/WorkspacePage'
import { decode, goArticle, goCase, useHash } from './hooks/useHash'
import { logout as endSession, sessionEnded } from './lib/api'
import { LoginPage } from './pages/LoginPage'

// Com "lembrar", o token fica no localStorage e sobrevive ao fechar o navegador; sem, só vale para a aba.
const storedToken = () => sessionStorage.getItem('nomos_token') || localStorage.getItem('nomos_token') || ''
function storeToken(value: string, remember = false) {
  sessionStorage.removeItem('nomos_token'); localStorage.removeItem('nomos_token')
  if (value) (remember ? localStorage : sessionStorage).setItem('nomos_token', value)
}

export function App() {
  const [token, setToken] = useState(storedToken)
  const lastCase = useRef('')
  const hash = useHash()
  const [, route, first, second, third] = hash.split('/').map(decode)
  if (route === 'casos' && first) lastCase.current = hash

  // O token guardado pode vencer, ser revogado ou sair em outra aba: confere ao abrir, ao voltar à aba e a cada mudança.
  useEffect(() => {
    function check() {
      const saved = storedToken()
      if (!saved) return setToken('')
      sessionEnded(saved).then(ended => { if (ended && storedToken() === saved) { storeToken(''); setToken('') } })
    }
    check()
    window.addEventListener('focus', check); window.addEventListener('storage', check)
    return () => { window.removeEventListener('focus', check); window.removeEventListener('storage', check) }
  }, [])

  function login(value: string, remember: boolean) { storeToken(value, remember); setToken(value) }
  function logout() {
    if (token) endSession(token)
    storeToken(''); setToken(''); location.hash = ''
  }

  if (!token) return <LoginPage onLogin={login} />
  return route === 'lei'
    ? <CorpusPage token={token} norm={first || 'cf'} selectedRef={second || '1'} onWorkspace={() => { location.hash = lastCase.current || '/casos' }} onLogout={logout} />
    : <WorkspacePage token={token} caseId={route === 'casos' && first ? first : null} section={route === 'casos' && (second === 'leis' || second === 'perfil') ? second : 'documentos'} requestedChat={route === 'casos' && third ? third : null} onSelectCase={goCase} onCorpus={() => goArticle('cf', '1')} onLogout={logout} />
}
