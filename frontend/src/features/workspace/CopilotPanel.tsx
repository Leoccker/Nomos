import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent, type Ref } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { ErrorCard } from '../../components/ErrorCard'
import { Skeleton } from '../../components/Skeleton'
import { scrollBehavior } from '../../hooks/a11y'
import type { Case, Chat, ChatMode, Citation, Message, Vote } from '../../lib/types'
import { AskForm, type Question } from './AskForm'
import { ChatList } from './ChatList'
import { ChatMessage, QuestionBubble } from './ChatMessage'

type Props = {
  ref?: Ref<HTMLElement>
  selected?: Case
  // items null: ainda não carregou ou falhou.
  list: { items: Chat[] | null; failed?: string }
  chatId: string | null
  messages: Message[] | null
  failed?: string
  onRetry: () => void
  feedback: Record<string, string>
  mode: ChatMode
  open: boolean
  visibleOnMobile: boolean
  busy: boolean
  pending: Question | null
  announce: string
  error: string
  onMode: (mode: ChatMode) => void
  onAsk: (payload: Question) => Promise<boolean>
  onOpenChat: (id: string) => void
  onDeleteChat: (chat: Chat) => void
  savedLaws: Set<string>
  onCitation: (citation: Citation, quote?: string) => void
  onAddLaw: (citation: Citation) => void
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

const WIDTH_KEY = 'nomos_chat_width'
const MIN_WIDTH = 340
const MAX_WIDTH = 760

function storedWidth(): number | null {
  try { return Number(localStorage.getItem(WIDTH_KEY)) || null } catch { return null }
}

// Desktop only: drag the panel's left edge or use the arrow keys; double-click restores the default width.
function useChatWidth() {
  const [width, setWidth] = useState(storedWidth)
  const resize = (value: number | null) => {
    // Keep room for the sidebar (282px) and a readable documents column.
    const max = Math.min(MAX_WIDTH, window.innerWidth - 282 - 420)
    const next = value === null ? null : Math.round(Math.max(MIN_WIDTH, Math.min(max, value)))
    setWidth(next)
    try { if (next === null) localStorage.removeItem(WIDTH_KEY); else localStorage.setItem(WIDTH_KEY, String(next)) } catch { /* sem armazenamento: vale só nesta sessão */ }
  }
  return [width, resize] as const
}

function ResizeHandle({ width, onResize }: { width: number | null; onResize: (value: number | null) => void }) {
  const current = () => width ?? document.querySelector<HTMLElement>('[data-chat-panel]')?.offsetWidth ?? 420
  const drag = (event: PointerEvent<HTMLDivElement>) => {
    if (event.buttons === 1) onResize(window.innerWidth - event.clientX)
  }
  const keys = (event: KeyboardEvent<HTMLDivElement>) => {
    const step = event.shiftKey ? 80 : 24
    const next = { ArrowLeft: current() + step, ArrowRight: current() - step, Home: MAX_WIDTH, End: MIN_WIDTH }[event.key]
    if (next === undefined) return
    event.preventDefault()
    onResize(next)
  }
  return <div
    role="separator"
    aria-orientation="vertical"
    aria-label="Largura do copiloto"
    aria-valuemin={MIN_WIDTH}
    aria-valuemax={MAX_WIDTH}
    aria-valuenow={width ?? undefined}
    title="Arraste para ajustar a largura · duplo clique restaura"
    tabIndex={0}
    className="group absolute inset-y-0 left-0 z-10 w-2 cursor-col-resize touch-none focus-visible:outline-none max-laptop:hidden"
    onPointerDown={event => { event.preventDefault(); event.currentTarget.setPointerCapture(event.pointerId) }}
    onPointerMove={drag}
    onDoubleClick={() => onResize(null)}
    onKeyDown={keys}
  ><span className="mx-auto block h-full w-0.5 bg-transparent group-hover:bg-navy-2 group-focus-visible:bg-navy-2 group-active:bg-navy-2" /></div>
}

export function CopilotPanel(props: Props) {
  const { ref, selected, list: saved, chatId, messages, failed, feedback, mode, open, visibleOnMobile, busy, pending, announce, error } = props
  const list = useRef<HTMLDivElement>(null)
  const [width, resize] = useChatWidth()
  const [listing, setListing] = useState(false)
  useEffect(() => setListing(false), [selected?.id])
  const openChat = (id: string) => {
    setListing(false); props.onOpenChat(id)
    // O botão clicado some ou é desativado. Num chat salvo o foco não vai ao campo, que abriria o teclado do celular.
    ;(id === 'novo' ? document.getElementById('question') : list.current)?.focus()
  }
  const missing = listing ? !saved.items : !messages
  const failure = listing ? saved.failed : failed
  useEffect(() => {
    if (!listing && (messages?.length || pending)) list.current?.scrollTo({ top: list.current.scrollHeight, behavior: scrollBehavior() })
  }, [messages?.length, selected?.id, chatId, pending, listing])

  return <>
    {open && <button className="fixed inset-0 z-21 hidden bg-scrim max-laptop:block max-mobile:hidden" aria-label="Fechar copiloto" onClick={props.onClose} />}
    <aside
      ref={ref}
      tabIndex={-1}
      aria-label="Copiloto Jurídico"
      data-chat-panel
      style={width ? { '--chat-w': `${width}px` } as CSSProperties : undefined}
      className={`relative flex h-full w-[var(--chat-w,clamp(392px,34vw,480px))] min-h-0 min-w-0 flex-col overflow-hidden border-l border-border bg-surface
        max-laptop:drawer max-laptop:fixed max-laptop:inset-y-0 max-laptop:right-0 max-laptop:z-22 max-laptop:w-[min(420px,92vw)] max-laptop:shadow-[-12px_0_30px_var(--color-shadow)]
        ${open ? 'max-laptop:delay-0' : 'max-laptop:invisible max-laptop:translate-x-[105%]'}
        max-mobile:visible max-mobile:static max-mobile:h-dvh max-mobile:w-full max-mobile:translate-x-0 max-mobile:border-0 max-mobile:shadow-none
        ${visibleOnMobile ? '' : 'max-mobile:hidden'}`}
    >
      <ResizeHandle width={width} onResize={resize} />
      <header className="flex flex-none items-start justify-between gap-2.5 border-b border-border px-[18px] pt-[17px] pb-3 max-mobile:items-center max-mobile:px-4 max-mobile:py-[13px]">
        <button className="hidden px-[7px] py-[3px] text-20 text-navy max-mobile:block" onClick={props.onOpenCases} aria-label="Abrir casos"><span aria-hidden="true">☰</span></button>
        <div className="flex min-w-0 flex-col gap-[3px] max-mobile:flex-1">
          <strong className="text-14 text-navy-dark">Copiloto Jurídico</strong>
          <span className="truncate text-12 text-muted">{selected ? `Sobre: ${selected.title}` : 'Selecione um caso para começar'}</span>
        </div>
        <button className="hidden flex-none text-20 leading-none text-muted max-laptop:block" onClick={props.onClose} aria-label="Fechar copiloto">×</button>
      </header>
      <div className="flex-none border-b border-border bg-surface-2 px-[17px] py-2.5">
        {selected && <div className="mb-2.5 flex items-center justify-between gap-2">
          <button type="button" className="min-h-9 rounded-md border border-border-strong bg-white px-2.5 text-12 font-bold text-navy" aria-expanded={listing} onClick={() => setListing(!listing)}>{listing ? 'Voltar ao chat' : `Chats salvos${saved.items ? ` (${saved.items.length})` : ''}`}</button>
          <button type="button" className="min-h-9 rounded-md px-2.5 text-12 font-bold text-navy underline-offset-2 hover:underline disabled:no-underline disabled:opacity-60" disabled={!chatId && messages !== null} onClick={() => openChat('novo')}>+ Novo chat</button>
        </div>}
        <ModeSwitch mode={mode} onMode={props.onMode} />
        {!selected?.is_confidential && <small className="mt-[7px] block text-12 text-muted">Fontes do caso e corpus público</small>}
      </div>
      <p className="sr-only" role="status">{announce}</p>
      <div className="flex min-h-0 flex-1 flex-col gap-[17px] overflow-y-auto px-4 py-[18px] max-mobile:py-3.5" ref={list} tabIndex={-1}>
        {!selected
          ? <EmptyState className="my-auto" icon="◇" heading="h3" title="Nenhum caso selecionado" action={<button className="rounded-md bg-navy px-3.5 py-2.5 font-bold text-white" onClick={props.onCreateCase}>Criar caso</button>}>
            Crie ou selecione um caso para conversar. Cada conversa fica dentro do seu caso.
          </EmptyState>
          : missing
            ? failure
              ? <ErrorCard title="Não foi possível carregar." message={failure} action="Tentar de novo" onAction={props.onRetry} />
              : <Skeleton variant="list" label="Carregando chats" />
          : listing
            ? <ChatList chats={saved.items ?? []} chatId={chatId} canDelete={selected.is_owner} onOpen={openChat} onDelete={props.onDeleteChat} />
          : !messages?.length && !pending
            ? <EmptyState className="my-auto" icon="§" heading="h3" title="Comece com uma pergunta">Consulte a legislação ou documentos prontos deste caso.</EmptyState>
            : messages?.map(message => <ChatMessage
              key={message.id}
              message={message}
              vote={feedback[message.id]}
              savedLaws={props.savedLaws}
              onCitation={props.onCitation}
              onAddLaw={props.onAddLaw}
              onVote={vote => props.onVote(message.id, vote)}
            />)}
        {pending && !listing && <QuestionBubble question={pending.question} mode={pending.mode} pending />}
        {/* Sempre presente (vazia, fica fora do layout): leitores de tela anunciam o texto que entra numa região já existente. */}
        <p className="-mt-2 text-center text-12 text-muted empty:sr-only" role="status">
          {pending && !listing && <>Pensando<span aria-hidden="true">
            <span className="animate-pulse">.</span><span className="animate-pulse [animation-delay:.2s]">.</span><span className="animate-pulse [animation-delay:.4s]">.</span>
          </span></>}
        </p>
      </div>
      {error && <div className="border-t border-red-bg px-[15px] py-2 text-12 text-red" role="alert">{error}</div>}
      {selected?.is_confidential && <div className="flex-none bg-navy px-4 py-2 text-12 font-bold text-white"><span aria-hidden="true">🔒</span> Confidencial · só trechos, sem resposta gerada por IA</div>}
      {selected && <AskForm caseId={selected.id} mode={mode} busy={busy || !messages} confidential={selected.is_confidential} onAsk={payload => { setListing(false); return props.onAsk(payload) }} />}
    </aside>
  </>
}
