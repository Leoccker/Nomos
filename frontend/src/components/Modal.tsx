import { useEffect, useRef, type ReactNode } from 'react'
import { Overline } from './Overline'

type Props = { id: string; overline: string; title: string; width: string; describedBy?: string; locked?: boolean; onClose: () => void; children: ReactNode }

// Diálogo nativo: fecha por Esc, "×", clique no fundo ou <form method="dialog">, sempre pelo close() nativo,
// para que o foco já possa voltar a quem abriu quando onClose roda.
export function Modal({ id, overline, title, width, describedBy, locked, onClose, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
    dialog.current?.querySelector<HTMLElement>('[data-autofocus]')?.focus()
  }, [])
  // locked: uma ação em andamento impede fechar por Esc, "×" ou clique no fundo.
  const close = () => { if (!locked) dialog.current?.close() }

  return <dialog
    ref={dialog}
    className={`m-auto max-h-[calc(100vh-30px)] ${width} overflow-auto rounded-md bg-white p-0 text-ink shadow-[0_16px_60px_var(--color-shadow)] backdrop:bg-scrim`}
    aria-labelledby={id}
    aria-describedby={describedBy}
    onClose={onClose}
    onCancel={event => { if (locked) event.preventDefault() }}
    onClick={event => { if (event.target === event.currentTarget) close() }}
  >
    <div className="p-[25px] max-mobile:p-4">
      <header className="flex items-start justify-between gap-3 border-b border-border pb-3">
        <div><Overline>{overline}</Overline><h2 id={id} className="my-[5px] font-serif text-20 text-navy">{title}</h2></div>
        <button className="min-h-11 min-w-11 text-28 text-muted disabled:opacity-40" onClick={close} disabled={locked} aria-label={`Fechar: ${title}`}>×</button>
      </header>
      {children}
    </div>
  </dialog>
}
