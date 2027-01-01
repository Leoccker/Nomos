import { useState } from 'react'
import { BrandCopy, BrandMark } from '../../components/Brand'
import { useEscape } from '../../hooks/a11y'
import type { Case } from '../../lib/types'

type Props = {
  cases: Case[]
  caseId: string | null
  open: boolean
  onClose: () => void
  onNewCase: () => void
  onSelect: (id: string) => void
  onDelete: (item: Case) => void
  onCorpus: () => void
  onLogout: () => void
  onDeleteAccount: () => void
}

const sideLink = 'mx-2.5 my-0.5 flex min-h-11 w-[calc(100%-20px)] items-center gap-[11px] rounded-md border-l-3 border-transparent px-3 py-[11px] text-left text-14 text-on-dark-soft hover:bg-[#1b304d] hover:text-white'

export function CaseSidebar({ cases, caseId, open, onClose, onNewCase, onSelect, onDelete, onCorpus, onLogout, onDeleteAccount }: Props) {
  const [filter, setFilter] = useState('')
  // Menu "⋯" aberto: posição fixa na tela, porque a lista rola e cortaria o menu do último caso.
  const [menu, setMenu] = useState<{ item: Case; top: number; right: number; trigger: HTMLElement } | null>(null)
  // Fecha devolvendo o foco ao "⋯" que abriu o menu.
  const closeMenu = () => { menu?.trigger.focus(); setMenu(null) }
  useEscape(menu !== null, closeMenu)
  const needle = filter.toLocaleLowerCase('pt-BR')
  const visible = cases.filter(item => `${item.title} nº ${item.number}`.toLocaleLowerCase('pt-BR').includes(needle))

  return <>
    <aside
      className={`focus-on-dark flex h-full min-w-0 flex-col overflow-hidden bg-navy-dark text-white
        max-mobile:drawer max-mobile:fixed max-mobile:inset-y-0 max-mobile:left-0 max-mobile:z-25 max-mobile:w-[min(84vw,280px)] max-mobile:shadow-[10px_0_30px_var(--color-shadow)]
        ${open ? 'max-mobile:delay-0' : 'max-mobile:invisible max-mobile:-translate-x-[105%]'}`}
      aria-label="Navegação principal"
    >
      <div className="flex items-center gap-2.5 px-[18px] pt-6 pb-[18px]"><BrandMark /><BrandCopy /></div>
      <button className="mx-[18px] mb-3.5 min-h-10 rounded-md bg-white text-14 font-bold text-navy-dark" onClick={onNewCase}>+ Novo caso</button>
      <label className="sr-only" htmlFor="case-search">Buscar caso</label>
      <input
        className="mx-[18px] mb-[11px] min-h-10 rounded-md border border-on-dark-border bg-on-dark-fill px-[11px] py-2.5 text-14 text-white placeholder:text-on-dark-muted [&::-webkit-search-cancel-button]:invert"
        id="case-search" type="search" placeholder="Buscar caso..." value={filter} onChange={event => setFilter(event.target.value)}
      />
      <div className="mx-[18px] mt-2.5 mb-[9px] text-12 font-bold tracking-[.08em] text-on-dark-muted">CASOS</div>
      <nav className="flex min-h-0 flex-col gap-1.5 overflow-auto px-2.5 pb-3" aria-label="Casos">
        {visible.map(item => {
          const active = caseId === item.id
          const opened = menu?.item.id === item.id
          return <div key={item.id} className="group relative">
            <button
              className={`flex min-h-[63px] w-full flex-col gap-[5px] rounded-md border-l-3 p-3 pr-10 text-left text-on-dark hover:bg-on-dark-hover ${active ? 'border-white bg-on-dark-hover' : 'border-transparent'}`}
              aria-current={active ? 'page' : undefined}
              onClick={() => onSelect(item.id)}
            >
              <strong className="text-14 leading-[1.3] wrap-anywhere">{item.title}</strong>
              <small className="text-12 text-on-dark-muted">nº {item.number} · {item.is_confidential ? <><span aria-hidden="true">🔒</span> Confidencial</> : 'Normal'}</small>
            </button>
            {item.is_owner && <button
              className={`absolute top-2 right-1.5 grid size-8 place-items-center rounded-md text-18 leading-none text-on-dark-muted hover:bg-[#1b304d] hover:text-white focus-visible:opacity-100 group-hover:opacity-100 max-mobile:opacity-100 ${opened ? 'opacity-100' : 'opacity-0'}`}
              aria-label={`Ações do caso ${item.title}`} aria-haspopup="menu" aria-expanded={opened}
              onClick={event => {
                const rect = event.currentTarget.getBoundingClientRect()
                setMenu(opened ? null : { item, top: rect.bottom + 4, right: window.innerWidth - rect.right, trigger: event.currentTarget })
              }}
            ><span aria-hidden="true">⋯</span></button>}
          </div>
        })}
        {cases.length === 0 && <p className="px-[9px] text-12 leading-normal text-on-dark-muted">Nenhum caso ainda. Crie o primeiro para começar.</p>}
      </nav>
      <div className="flex-1" />
      <button className={`${sideLink} mt-2.5`} onClick={onCorpus}><span className="inline-grid w-[22px] place-items-center font-serif text-16" aria-hidden="true">§</span> Legislação</button>
      <button className={sideLink} onClick={onLogout}>Sair da conta</button>
      <button className={`${sideLink} mb-5`} onClick={onDeleteAccount}>Excluir conta</button>
    </aside>
    {open && <button className="fixed inset-0 z-24 hidden bg-scrim max-mobile:block" aria-label="Fechar menu" onClick={onClose} />}
    {menu && <>
      <div className="fixed inset-0 z-30" aria-hidden="true" onClick={closeMenu} />
      <div role="menu" aria-label={`Ações do caso ${menu.item.title}`} className="fixed z-31 min-w-40 rounded-md bg-white py-1 shadow-[0_8px_30px_var(--color-shadow)]" style={{ top: menu.top, right: menu.right }}>
        <button role="menuitem" autoFocus className="min-h-10 w-full px-3 text-left text-14 font-semibold text-red hover:bg-red-bg focus:bg-red-bg"
          onClick={() => { const item = menu.item; closeMenu(); onDelete(item) }}>Excluir caso</button>
      </div>
    </>}
  </>
}
