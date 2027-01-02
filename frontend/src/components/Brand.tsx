// Sigma lapidar: a cor vem do texto em volta.
export function BrandMark({ className = 'size-8' }: { className?: string }) {
  return <svg className={`flex-none ${className}`} viewBox="8 6 48 52" aria-hidden="true">
    <path d="M52 11H12l20 21-20 21h40" fill="none" stroke="currentColor" strokeWidth="8" strokeMiterlimit="8" />
  </svg>
}

export function BrandName({ className = 'text-28' }: { className?: string }) {
  return <strong className={`font-serif leading-none font-semibold tracking-[-.025em] ${className}`}>Nomos</strong>
}
