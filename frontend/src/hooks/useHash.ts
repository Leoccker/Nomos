import { useEffect, useState } from 'react'
import type { Norm } from '../lib/types'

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

export const goArticle = (norm: Norm, ref: string) => { location.hash = `/lei/${norm}/${encodeURIComponent(ref)}` }
export const goCase = (id: string) => { location.hash = `/casos/${id}` }
export const goLaws = (id: string) => { location.hash = `/casos/${id}/leis` }
export const goProfile = (id: string) => { location.hash = `/casos/${id}/perfil` }
