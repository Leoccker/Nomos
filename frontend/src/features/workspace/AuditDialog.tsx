import { useEffect, useRef } from 'react'
import { Overline } from '../../components/Overline'
import type { AuditEvent } from '../../lib/types'

export function AuditDialog({ events, onClose }: { events: AuditEvent[]; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { if (!dialog.current?.open) dialog.current?.showModal() }, [])

  return <dialog
    ref={dialog}
    className="m-auto max-h-[calc(100vh-30px)] w-[min(calc(100%-30px),790px)] overflow-auto rounded-md bg-white p-0 text-ink shadow-[0_16px_60px_var(--color-shadow)] backdrop:bg-scrim"
    aria-labelledby="audit-title"
    onClose={onClose}
    onClick={event => { if (event.target === event.currentTarget) onClose() }}
  >
    <div className="p-[25px] max-mobile:p-4">
      <header className="flex items-start justify-between gap-3 border-b border-border pb-3">
        <div><Overline>REGISTRO DO CASO</Overline><h2 id="audit-title" className="my-[5px] font-serif text-20 text-navy">Auditoria</h2></div>
        <button className="text-28 text-muted" autoFocus onClick={onClose} aria-label="Fechar auditoria">×</button>
      </header>
      <p className="my-3 text-12 leading-[1.6] text-muted">Eventos de acesso e alteração, sem conteúdo de perguntas ou documentos.</p>
      {events.length
        ? <ul className="my-4 max-h-[55vh] overflow-auto">{events.map(event => <li key={event.id} className="flex justify-between gap-3 border-t border-border py-3 text-12 max-mobile:block">
          <strong>{event.operation}</strong>
          <span className="text-muted max-mobile:mt-1 max-mobile:block">{new Date(event.created_at).toLocaleString('pt-BR')} · {event.outcome}</span>
        </li>)}</ul>
        : <p className="my-3">Nenhum evento registrado.</p>}
    </div>
  </dialog>
}
