import { useEffect, useRef, type Ref } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { scrollBehavior } from '../../hooks/a11y'
import type { Case, ChatMode, Citation, Message, Vote } from '../../lib/types'
import { AskForm, type Question } from './AskForm'
import { ChatMessage } from './ChatMessage'

type Props = {
  ref?: Ref<HTMLElement>
  selected?: Case
  messages: Message[]
  feedback: Record<string, string>
  mode: ChatMode
  open: boolean
  visibleOnMobile: boolean
  busy: boolean
  progress: string
  announce: string
  error: string
  onMode: (mode: ChatMode) => void
  onAsk: (payload: Question) => Promise<boolean>
  onCitation: (citation: Citation, quote?: string) => void
  onVote: (messageId: string, vote: Vote) => void
  onOpenCases: () => void
  onClose: () => void
  onCreateCase: () => void
}

function ModeSwitch({ mode, onMode }: { mode: ChatMode; onMode: (mode: ChatMode) => void }) {
  const option = (value: ChatMode, label: string) => <button
    type="button"
    className={`flex-1 rounded-lg px-1.5 py-2 text-12 font-bold ${mode === value ? 'bg-navy text-white' : 'text-muted'}`}
    aria-pressed={mode === value}
    onClick={() => onMode(value)}
  >{label}</button>
  return <div className="flex gap-[3px] rounded-lg bg-track p-[3px]" role="group" aria-label="Tipo de consulta">
    {option('pergunta', 'Pergunta')}{option('situacao', 'Descrever situação')}
  </div>
}

export function CopilotPanel(props: Props) {
  const { ref, selected, messages, feedback, mode, open, visibleOnMobile, busy, progress, announce, error } = props
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (messages.length) list.current?.scrollTo({ top: list.current.scrollHeight, behavior: scrollBehavior() })
  }, [messages.length, selected?.id])

  return <>
    {open && <button className="fixed inset-0 z-21 hidden bg-scrim max-laptop:block max-mobile:hidden" aria-label="Fechar copiloto" onClick={props.onClose} />}
    <aside
      ref={ref}
      tabIndex={-1}
      aria-label="Copiloto Jurídico"
      className={`flex h-full min-h-0 min-w-0 flex-col overflow-hidden border-l border-border bg-surface
        max-laptop:drawer max-laptop:fixed max-laptop:inset-y-0 max-laptop:right-0 max-laptop:z-22 max-laptop:w-[min(420px,92vw)] max-laptop:shadow-[-12px_0_30px_var(--color-shadow)]
        ${open ? 'max-laptop:delay-0' : 'max-laptop:invisible max-laptop:translate-x-[105%]'}
        max-mobile:visible max-mobile:static max-mobile:h-dvh max-mobile:w-full max-mobile:translate-x-0 max-mobile:border-0 max-mobile:shadow-none
        ${visibleOnMobile ? '' : 'max-mobile:hidden'}`}
    >
      <header className="flex flex-none items-start justify-between gap-2.5 border-b border-border px-[18px] pt-[17px] pb-3 max-mobile:items-center max-mobile:px-4 max-mobile:py-[13px]">
        <button className="hidden px-[7px] py-[3px] text-20 text-navy max-mobile:block" onClick={props.onOpenCases} aria-label="Abrir casos"><span aria-hidden="true">☰</span></button>
        <div className="flex min-w-0 flex-col gap-[3px] max-mobile:flex-1">
          <strong className="text-14 text-navy-dark">Copiloto Jurídico</strong>
          <span className="truncate text-12 text-muted">{selected ? `Sobre: ${selected.title}` : 'Selecione um caso para começar'}</span>
        </div>
        <button className="hidden flex-none text-20 leading-none text-muted max-laptop:block" onClick={props.onClose} aria-label="Fechar copiloto">×</button>
      </header>
      <div className="flex-none border-b border-border bg-surface-2 px-[17px] py-2.5">
        <ModeSwitch mode={mode} onMode={props.onMode} />
        {!selected?.is_confidential && <small className="mt-[7px] block text-12 text-muted">Fontes do caso e corpus público</small>}
      </div>
      <p className="sr-only" role="status">{announce}</p>
      <div className="flex min-h-0 flex-1 flex-col gap-[17px] overflow-y-auto px-4 py-[18px] max-mobile:py-3.5" ref={list}>
        {!selected
          ? <EmptyState className="my-auto" icon="◇" heading="h3" title="Nenhum caso selecionado" action={<button className="rounded-md bg-navy px-3.5 py-2.5 font-bold text-white" onClick={props.onCreateCase}>Criar caso</button>}>
            Crie ou selecione um caso para conversar. Cada conversa fica dentro do seu caso.
          </EmptyState>
          : messages.length === 0
            ? <EmptyState className="my-auto" icon="§" heading="h3" title="Comece com uma pergunta">Consulte a Constituição, o ADCT ou documentos prontos deste caso.</EmptyState>
            : messages.map(message => <ChatMessage
              key={message.id}
              message={message}
              vote={feedback[message.id]}
              onCitation={props.onCitation}
              onVote={vote => props.onVote(message.id, vote)}
            />)}
      </div>
      {error && <div className="border-t border-red-bg px-[15px] py-2 text-12 text-red" role="alert">{error}</div>}
      {selected?.is_confidential && <div className="flex-none bg-navy px-4 py-2 text-12 font-bold text-white"><span aria-hidden="true">🔒</span> Confidencial · só evidências locais</div>}
      {selected && <AskForm caseId={selected.id} mode={mode} busy={busy} progress={progress} onAsk={props.onAsk} />}
    </aside>
  </>
}
