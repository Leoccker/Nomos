import { useEffect } from 'react'

export const scrollBehavior = (): ScrollBehavior => matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'

export function useTitle(title: string) {
  useEffect(() => { document.title = title }, [title])
}

// href="#main" would clobber the hash router, so focus the target directly.
export function SkipLink() {
  return <a className="skip-link" href="#main" onClick={event => { event.preventDefault(); document.getElementById('main')?.focus() }}>Pular para o conteúdo</a>
}
