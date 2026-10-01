import type { ReactNode } from 'react'

type Props = { icon: string; title: string; children: ReactNode; heading?: 'h2' | 'h3'; action?: ReactNode; className?: string }

export function EmptyState({ icon, title, children, heading: Heading = 'h2', action, className = '' }: Props) {
  return <div className={`px-5 py-10 text-center text-muted ${className}`}>
    <span className="text-28 text-navy-2" aria-hidden="true">{icon}</span>
    <Heading className="mt-2.5 mb-1.5 text-16 text-navy">{title}</Heading>
    <p className="my-3 text-12 leading-[1.6]">{children}</p>
    {action}
  </div>
}
