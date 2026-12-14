import type { Case, CaseSection } from '../../lib/types'

type Props = { selected?: Case; auditBusy: boolean; onAudit: () => void; onDelete: () => void; section: CaseSection; onDocuments: () => void; onLaws: () => void; onProfile: () => void; onChat: () => void }

const tab = 'min-h-[43px] border-b-2 px-0.5 py-2.5 text-14 font-semibold whitespace-nowrap'
const on = 'border-navy text-navy-dark'
const off = 'border-transparent text-muted'

export function ConfidentialBadge({ confidential }: { confidential: boolean }) {
  return confidential ? <><span aria-hidden="true">🔒</span> Confidencial</> : <>Normal</>
}

export function CaseHeader({ selected, auditBusy, section, onAudit, onDelete, onDocuments, onLaws, onProfile, onChat }: Props) {
  return <header className="flex-none px-[clamp(20px,2.5vw,36px)] pt-6 max-mobile:px-[17px] max-mobile:pt-[17px]">
    <span className="mb-3 block truncate text-12 text-muted">Casos / {selected ? `nº ${selected.number} · ${selected.title}` : 'Novo caso'}</span>
    <div className="flex items-center justify-between gap-3.5 max-mobile:items-start">
      <div className="flex min-w-0 flex-wrap items-center gap-3 max-mobile:gap-2">
        <h1 className="text-20 leading-[1.3] wrap-anywhere text-navy-dark">{selected?.title || 'Meus casos'}</h1>
        {selected && <span className={`rounded-lg px-2.5 py-[5px] text-12 font-bold whitespace-nowrap ${selected.is_confidential ? 'bg-green-bg text-green' : 'bg-blue-bg text-blue-tag'}`}>
          <ConfidentialBadge confidential={selected.is_confidential} />
        </span>}
      </div>
      {selected?.is_owner && <div className="flex flex-none gap-2">
        <button className="min-h-[38px] rounded-md border border-border-strong bg-surface px-[11px] py-[9px] text-12 font-bold text-navy max-mobile:px-2 max-mobile:py-[7px]" onClick={onAudit} disabled={auditBusy}>Ver auditoria</button>
        <button className="min-h-[38px] rounded-md border border-red-line bg-surface px-[11px] py-[9px] text-12 font-bold text-red max-mobile:px-2 max-mobile:py-[7px]" onClick={onDelete}>Excluir caso</button>
      </div>}
    </div>
    <p className="mt-[9px] text-12 leading-normal text-muted">
      {selected ? selected.is_confidential ? 'Evidências locais · Constituição, ADCT e documentos deste caso' : 'Constituição, ADCT e documentos deste caso' : 'Crie um caso para reunir documentos e perguntas.'}
    </p>
    <nav className="mt-[18px] flex items-center gap-[25px] overflow-auto border-b border-border max-mobile:mt-[15px]" aria-label="Seções do caso">
      <button className={`${tab} ${section === 'documentos' ? on : off}`} aria-current={section === 'documentos' ? 'page' : undefined} onClick={onDocuments}>Documentos</button>
      <button className={`${tab} ${section === 'leis' ? on : off}`} aria-current={section === 'leis' ? 'page' : undefined} onClick={onLaws}>Leis aplicáveis</button>
      <button className={`${tab} ${section === 'perfil' ? on : off}`} aria-current={section === 'perfil' ? 'page' : undefined} onClick={onProfile}>Perfil</button>
      <button className={`${tab} hidden ${off} max-laptop:block`} onClick={onChat}>Copiloto</button>
    </nav>
  </header>
}
