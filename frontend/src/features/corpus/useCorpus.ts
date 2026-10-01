import { useEffect, useState } from 'react'
import { loadArticles, readJson } from '../../lib/api'
import type { Article, ArticleDetail, Norm } from '../../lib/types'

const isAbort = (cause: Error) => cause.name === 'AbortError'

// Lista, artigo aberto e busca de uma norma; `retry` recarrega tudo após um erro.
export function useCorpus(norm: Norm, selectedRef: string, search: string) {
  const [articles, setArticles] = useState<Article[]>([])
  const [results, setResults] = useState<Article[] | null>(null)
  const [detail, setDetail] = useState<ArticleDetail | null>(null)
  const [loadingList, setLoadingList] = useState(true)
  const [loadingDetail, setLoadingDetail] = useState(true)
  const [searching, setSearching] = useState(false)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setLoadingList(true)
    setError('')
    setArticles([])
    loadArticles(norm, controller.signal)
      .then(setArticles)
      .catch((cause: Error) => { if (!isAbort(cause)) setError(cause.message) })
      .finally(() => { if (!controller.signal.aborted) setLoadingList(false) })
    return () => controller.abort()
  }, [norm, retry])

  useEffect(() => {
    const controller = new AbortController()
    setLoadingDetail(true)
    setDetail(null)
    readJson<ArticleDetail>(`/api/v1/corpus/articles/${encodeURIComponent(selectedRef)}?norm=${norm}`, controller.signal)
      .then(setDetail)
      .catch((cause: Error) => { if (!isAbort(cause) && !cause.message.includes('404')) setError(cause.message) })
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
      .catch((cause: Error) => { if (!isAbort(cause)) setError(cause.message) })
      .finally(() => { if (!controller.signal.aborted) setSearching(false) })
    return () => controller.abort()
  }, [norm, search, retry])

  const reload = () => { setError(''); setRetry(count => count + 1) }
  return { articles, results, detail, loadingList, loadingDetail, searching, error, setError, reload }
}
