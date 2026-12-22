import { Modal } from '../../components/Modal'
import type { AuditEvent } from '../../lib/types'

export function AuditDialog({ events, onClose }: { events: AuditEvent[]; onClose: () => void }) {
  return <Modal id="audit-title" overline="REGISTRO DO CASO" title="Auditoria" width="w-[min(calc(100%-30px),790px)]" onClose={onClose}>
    <p className="my-3 text-12 leading-[1.6] text-muted">Eventos de acesso e alteração, sem conteúdo de perguntas ou documentos. A lista mostra os 200 mais recentes; consultas seguidas do mesmo usuário à lista de documentos (document.list) aparecem como uma só, com a data da primeira.</p>
    {events.length
      ? <ul className="my-4 max-h-[55vh] overflow-auto">{events.map(event => <li key={event.id} className="flex justify-between gap-3 border-t border-border py-3 text-12 max-mobile:block">
        <strong>{event.operation}</strong>
        <span className="text-muted max-mobile:mt-1 max-mobile:block">{new Date(event.created_at).toLocaleString('pt-BR')} · {event.outcome}</span>
      </li>)}</ul>
      : <p className="my-3">Nenhum evento registrado.</p>}
  </Modal>
}
