import type { ReactNode } from 'react'

export function Overline({ children }: { children: ReactNode }) {
  return <span className="text-12 font-bold tracking-[.09em] text-navy-2">{children}</span>
}
