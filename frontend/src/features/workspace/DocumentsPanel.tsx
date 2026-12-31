import { statusLabel } from '../../lib/labels'
import type { CaseDocument } from '../../lib/types'

type Props = { documents: CaseDocument[]; uploading: boolean; canDelete: boolean; onUpload: (file: File) => void; onOpen: (document: CaseDocument) => void; onDelete: (document: CaseDocument) => void }

function UploadControl({ compact, uploading, onUpload }: { compact: boolean; uploading: boolean; onUpload: (file: File) => void }) {
  return <label
    className={`relative flex cursor-pointer items-center justify-center rounded-lg border-2 border-dashed border-border-strong bg-surface-2 p-5 text-center text-navy-dark focus-within:outline-3 focus-within:outline-navy-2 hover:border-navy
      ${compact ? 'min-h-[74px] flex-row flex-wrap gap-2' : 'min-h-[125px] flex-col gap-1.5'}`}
    onDragOver={event => event.preventDefault()}
    onDrop={event => { event.preventDefault(); const file = event.dataTransfer.files[0]; if (file) onUpload(file) }}
  >
    <span className={`text-blue-tag ${compact ? 'text-16' : 'text-20'}`} aria-hidden="true">⇧</span>
    <strong className="text-14">{uploading ? 'Enviando arquivo…' : compact ? 'Enviar outro documento' : 'Arraste arquivos aqui ou clique para enviar'}</strong>
    <small className="text-12 text-muted">PDF, DOCX ou TXT · até 20 MiB</small>
    <input className="absolute size-px opacity-0" type="file" accept=".pdf,.docx,.txt" disabled={uploading} onChange={event => { const file = event.target.files?.[0]; if (file) onUpload(file); event.target.value = '' }} />
  </label>
}

function DocumentItem({ document, onOpen, onDelete }: { document: CaseDocument; onOpen: () => void; onDelete?: () => void }) {
  const ready = Boolean(document.current_version_id)
  const status = document.latest_processing_status || document.processing_status || 'queued'
  return <li className="flex min-w-0 items-stretch rounded-md border border-border bg-surface-2 has-[button:first-child:enabled:hover]:border-navy">
    <button className="flex min-h-[62px] min-w-0 flex-1 items-center gap-3 rounded-md px-3.5 py-3 text-left disabled:cursor-default" onClick={onOpen} disabled={!ready}>
      <span className="grid size-[35px] flex-none place-items-center rounded-md bg-blue-bg text-12 font-bold text-blue-tag">{document.name.split('.').pop()?.toUpperCase() || 'ARQ'}</span>
      <span className="flex min-w-0 flex-1 flex-col gap-[3px]">
        <strong className="text-12 wrap-anywhere text-navy-dark">{document.name}</strong>
        <small className="text-12 text-muted">Versão {document.latest_version_no || document.version_no || '—'} · {statusLabel[status] || status}</small>
        {ready && document.latest_version_no !== document.version_no && <small className="text-12 text-muted">Versão disponível: {document.version_no}</small>}
      </span>
      <span className="text-12 whitespace-nowrap text-navy-2 max-mobile:hidden">{ready ? 'Abrir texto ›' : 'Aguarde'}</span>
    </button>
    {onDelete && <button className="min-w-11 flex-none rounded-r-[calc(var(--radius-md)-1px)] px-3 text-12 font-semibold text-red hover:bg-red-bg" aria-label={`Excluir documento: ${document.name}`} onClick={onDelete}>Excluir</button>}
  </li>
}

export function DocumentsPanel({ documents, uploading, canDelete, onUpload, onOpen, onDelete }: Props) {
  return <section aria-label="Documentos do caso">
    <div className="mb-[13px] flex items-center justify-between">
      <h2 className="text-14 text-navy-dark">Documentos do caso</h2>
      <span className="text-12 text-muted">{documents.length} {documents.length === 1 ? 'arquivo' : 'arquivos'}</span>
    </div>
    <UploadControl compact={documents.length > 0} uploading={uploading} onUpload={onUpload} />
    {documents.length === 0
      ? <p className="mx-0.5 my-3 text-12 leading-[1.6] text-muted">Os documentos enviados aparecerão aqui. Você também pode perguntar ao copiloto apenas sobre a legislação.</p>
      : <ul className="mt-[17px] flex flex-col gap-2">{documents.map(document => <DocumentItem key={document.id} document={document} onOpen={() => onOpen(document)} onDelete={canDelete ? () => onDelete(document) : undefined} />)}</ul>}
  </section>
}
