import { BrandCopy, BrandMark } from '../../components/Brand'
import type { Norm } from '../../lib/types'

// Entre tablet e desktop a barra vira um trilho de 64px só com ícones; as normas mostram a sigla.
const rail = 'tablet:max-desktop:hidden'

type LinkProps = { icon: string; label: string; short?: string; active?: boolean; onClick: () => void }

function SideLink({ icon, label, short, active = false, onClick }: LinkProps) {
  return <button
    className={`my-0.5 mr-3 ml-2.5 flex min-h-11 shrink-0 items-center gap-[11px] rounded-md border-l-3 px-3 py-[11px] text-left text-14 hover:bg-[#1b304d] hover:text-white
      tablet:max-desktop:my-1 tablet:max-desktop:mr-1.5 tablet:max-desktop:ml-1.5 tablet:max-desktop:justify-center tablet:max-desktop:border-b-3 tablet:max-desktop:border-l-0 tablet:max-desktop:px-0 tablet:max-desktop:py-2.5
      ${active ? 'border-white bg-[#233a57] font-semibold text-white' : 'border-transparent text-on-dark-soft'}`}
    aria-current={active ? 'page' : undefined}
    onClick={onClick}
  >
    <span className={`inline-grid w-[22px] place-items-center font-serif text-16 ${short ? rail : ''}`} aria-hidden="true">{icon}</span>
    {short && <span className="hidden text-center text-12 tablet:max-desktop:inline">{short}</span>}
    <span className={rail}>{label}</span>
  </button>
}

type Props = { norms: Norm[]; norm: string; open: boolean; onClose: () => void; onChooseNorm: (norm: string) => void; onWorkspace: () => void; onLogout: () => void }

export function CorpusSidebar({ norms, norm, open, onClose, onChooseNorm, onWorkspace, onLogout }: Props) {
  return <>
    {open && <button className="fixed inset-0 z-39 hidden bg-[rgba(11,23,40,.55)] max-tablet:block" aria-label="Fechar navegação" onClick={onClose} />}
    <aside
      className={`focus-on-dark flex min-w-0 flex-col bg-navy-dark text-white
        max-tablet:drawer max-tablet:fixed max-tablet:inset-y-0 max-tablet:left-0 max-tablet:z-40 max-tablet:w-[284px]
        ${open ? 'max-tablet:delay-0' : 'max-tablet:invisible max-tablet:-translate-x-full'}`}
      aria-label="Navegação principal"
    >
      <div className="flex items-center gap-2.5 px-[18px] pt-5 pb-[15px] tablet:max-desktop:p-[15px_16px]">
        <BrandMark />
        <BrandCopy className={rail} />
        <button className="ml-auto hidden size-[38px] text-20 text-white max-tablet:block" onClick={onClose} aria-label="Fechar menu">×</button>
      </div>
      <div className={`mx-[18px] mt-[30px] mb-2.5 text-12 font-bold tracking-[.08em] text-on-dark-muted ${rail}`}>BIBLIOTECA JURÍDICA</div>
      <SideLink icon="⌂" label="Meus casos" onClick={onWorkspace} />
      <nav className="flex min-h-0 flex-1 flex-col overflow-y-auto" aria-label="Normas">
        {norms.map(item => <SideLink key={item.key} icon="§" label={item.title} short={item.unit === 'Art.' ? item.label : item.key.toUpperCase()} active={norm === item.key} onClick={() => onChooseNorm(item.key)} />)}
      </nav>
      <div className="mx-4 flex items-center gap-[11px] border-t border-[#2c3b50] px-0.5 pt-4 pb-5 text-14 leading-[1.4] text-white tablet:max-desktop:mx-2.5 tablet:max-desktop:justify-center tablet:max-desktop:px-0 tablet:max-desktop:py-3">
        <span className="grid size-[34px] flex-none place-items-center rounded-full bg-blue-bg text-16 text-navy-dark" aria-hidden="true">⚖</span>
        <span className={rail}>Corpus público<br /><small className="text-12 text-on-dark-muted">Textos do Planalto, do STF e do STJ</small></span>
        <button onClick={onLogout} className="ml-auto min-h-6 px-1 py-2 text-12 text-white underline">Sair</button>
      </div>
    </aside>
  </>
}
