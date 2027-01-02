import type { ReactNode } from 'react'

// Avisos não usam cor de destaque: o amarelo é só do trecho citado.
export function Notice({ className = 'mb-3', children }: { className?: string; children: ReactNode }) {
  return <div className={`flex gap-2 rounded-md border border-border bg-paper px-3 py-2 text-12 leading-normal text-ink ${className}`}>
    <span className="mt-px grid size-4 flex-none place-items-center rounded-full border border-ink text-[10px] leading-none font-bold" aria-hidden="true">!</span>
    <p>{children}</p>
  </div>
}
