import { useRef, useState, type FocusEvent, type KeyboardEvent } from 'react'

type Props = { label: string; saved: boolean; onAdd: () => void }

export function SourceMenu({ label, saved, onAdd }: Props) {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)

  // Escape fecha só o menu; o copiloto, que ouve o document, continua aberto.
  const keys = (event: KeyboardEvent) => {
    if (event.key !== 'Escape' || !open) return
    event.stopPropagation(); setOpen(false); trigger.current?.focus()
  }
  const leave = (event: FocusEvent) => { if (!root.current?.contains(event.relatedTarget as Node | null)) setOpen(false) }

  return <div ref={root} className="absolute top-1 right-1" onKeyDown={keys} onBlur={leave}>
    <button ref={trigger} type="button" onMouseDown={event => event.preventDefault()} className="min-h-6 min-w-6 rounded-md leading-none text-muted hover:text-navy-dark" aria-haspopup="menu" aria-expanded={open} aria-label={`Mais ações: ${label}`} onClick={() => setOpen(!open)}>⋯</button>
    {open && <div role="menu" onMouseDown={event => event.preventDefault()} className="absolute top-full right-0 z-10 mt-1 rounded-md border border-border-strong bg-white p-1 shadow-[0_2px_8px_var(--color-shadow)]">
      <button type="button" role="menuitem" autoFocus aria-disabled={saved} className="rounded-md px-2.5 py-1.5 text-left text-12 whitespace-nowrap text-navy-dark hover:bg-paper aria-disabled:text-muted" onClick={() => { if (!saved) onAdd() }}>
        {saved ? 'Adicionada às leis aplicáveis ✓' : 'Adicionar às leis aplicáveis'}
      </button>
    </div>}
  </div>
}
