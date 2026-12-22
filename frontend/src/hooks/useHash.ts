import { useEffect, useState } from 'react'
import type { CaseSection } from '../lib/types'

export const decode = (value = '') => { try { return decodeURIComponent(value) } catch { return value } }

export function useHash() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const update = () => setHash(location.hash)
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return hash
}

export const goArticle = (norm: string, ref: string) => { location.hash = `/lei/${norm}/${encodeURIComponent(ref)}` }
export const goCase = (id: string, section: CaseSection = 'documentos', chat?: string | null) => { location.hash = `/casos/${id}/${section}${chat ? `/${chat}` : ''}` }
// Troca só o chat ('novo' = em branco), na seção que estiver aberta; replace não cria uma entrada no histórico.
export const goChat = (id: string, chat: string, replace = false) => {
  const hash = `#/casos/${id}/${location.hash.split('/')[3] || 'documentos'}/${chat}`
  if (replace) location.replace(hash); else location.hash = hash
}
