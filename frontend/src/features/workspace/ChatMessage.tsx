import type { ReactNode } from 'react'
import { citationNumbers, lawKey, splitCitations } from '../../lib/citations'
import { claimKindLabel, messageLabel, periodLabel, scopeLabel } from '../../lib/labels'
import { SourceMenu } from './SourceMenu'
import type { ChatMode, Citation, Claim, Message, Vote } from '../../lib/types'

type Props = { message: Message; vote?: string; savedLaws: Set<string>; onCitation: (citation: Citation, quote?: string) => void; onAddLaw: (citation: Citation) => void; onVote: (vote: Vote) => void }

const statusStyle: Record<Message['status'], { answer: string; label: string; icon: ReactNode }> = {
  answered: { answer: 'border-green', label: 'text-green', icon: '✓' },
  evidence_only: { answer: 'border-navy', label: 'text-navy', icon: <span className="font-serif">§</span> },
  insufficient_basis: {
    answer: 'rounded-r-md border-amber-line bg-amber-bg py-2.5 pr-3',
    label: 'text-amber',
    icon: <span className="grid size-[18px] place-items-center rounded-full border-2 border-amber text-12 leading-none">!</span>,
  },
}

const foot = 'mt-2 border-t border-hairline pt-2 text-12 leading-normal text-muted'
// Sem resposta redigida (full), o cartão traz o trecho inteiro: o começo da página quase nunca é a parte que interessa.
// Cartões de fonte: o foco do teclado recebe o mesmo destaque do mouse.
const sourceCard = 'max-w-full rounded-lg border px-[9px] py-1.5 text-left transition hover:shadow-[0_1px_4px_var(--color-shadow)] focus-visible:shadow-[0_1px_4px_var(--color-shadow)]'
const citedCard = 'border-border-strong bg-blue-bg text-navy-dark hover:border-navy hover:bg-[#dfe7f2] focus-visible:border-navy focus-visible:bg-[#dfe7f2]'
const consultedCard = 'border-hairline bg-white text-muted hover:border-border-strong hover:bg-paper hover:text-navy-dark focus-visible:border-border-strong focus-visible:bg-paper focus-visible:text-navy-dark'

function ClaimLine({ claim, index, citations, numbers, onCitation }: { claim: Claim; index: number; citations: Citation[]; numbers: Map<string, number>; onCitation: Props['onCitation'] }) {
  const supports = claim.supports?.length ? claim.supports : claim.citation_id ? [{ citation_id: claim.citation_id, quote: '' }] : []
  return <p className="my-2 font-serif text-15 leading-[1.7]">
    {claim.kind && claim.kind !== 'quote' && <strong className="mb-[3px] block text-12 font-bold tracking-[.04em] text-navy-2 uppercase">{claimKindLabel[claim.kind]}</strong>}
    {claim.text}{' '}
    {supports.map((support, sourceIndex) => <button
      key={`${support.citation_id}-${sourceIndex}`}
      className="min-h-6 min-w-6 px-1 py-0.5 font-bold text-navy-2 underline"
      onClick={() => { const item = citations.find(citation => citation.id === support.citation_id); if (item) onCitation(item, support.quote) }}
      aria-label={`Abrir fonte ${numbers.get(support.citation_id)} da afirmação ${index + 1}`}
    >[{numbers.get(support.citation_id)}]</button>)}
  </p>
}

function SourceList({ title, items, numbers, muted, full, savedLaws, onCitation, onAddLaw }: { title?: string; items: Citation[]; numbers: Map<string, number>; muted?: boolean; full?: boolean } & Pick<Props, 'savedLaws' | 'onCitation' | 'onAddLaw'>) {
  return <section className="mt-2.5" aria-label={title ?? 'Trechos encontrados'}>
    {title && <h4 className="mb-1.5 text-12 font-bold tracking-[.04em] text-muted uppercase">{title}</h4>}
    <div className="flex flex-wrap gap-1.5">
      {items.map(citation => <div key={citation.id} className="relative max-w-full">
        <button className={`${sourceCard} ${muted ? consultedCard : citedCard} ${citation.source_type === 'legislation' ? 'pr-8' : ''}`} onClick={() => onCitation(citation)}>
          <strong className="block text-12">[{numbers.get(citation.id)}] {citation.label}</strong>
          {citation.valid_to && <small className="block text-12 text-amber">Redação de {periodLabel(citation)}</small>}
          {full
            ? <span className="mt-[3px] block font-serif text-14 leading-[1.6] whitespace-pre-line wrap-anywhere text-ink">{citation.excerpt}</span>
            : <small className="mt-[3px] block text-12 leading-[1.4] text-muted">{citation.excerpt.slice(0, 130)}{citation.excerpt.length > 130 ? '…' : ''}</small>}
        </button>
        {citation.source_type === 'legislation' && <SourceMenu label={citation.label} saved={savedLaws.has(lawKey(citation))} onAdd={() => onAddLaw(citation)} />}
      </div>)}
    </div>
  </section>
}

function Answer({ message, savedLaws, onCitation, onAddLaw }: Pick<Props, 'message' | 'savedLaws' | 'onCitation' | 'onAddLaw'>) {
  const { cited, consulted } = splitCitations(message.citations, message.claims)
  const numbers = citationNumbers([...cited, ...consulted])
  // Falha do provedor não é falta de base: diz que o sistema caiu e mostra só os trechos da busca local, se houver.
  if (message.generator_status === 'unavailable') return <>
    <p className="my-2 text-14 leading-[1.6]">{message.generator_error === 503 ? 'Erro 503: alta demanda por parte do provedor.' : `Erro${message.generator_error ? ` ${message.generator_error}` : ''}: o provedor do modelo não respondeu.`}</p>
    {message.citations.length > 0 && <SourceList title="Trechos da busca local" items={message.citations} numbers={numbers} muted full savedLaws={savedLaws} onCitation={onCitation} onAddLaw={onAddLaw} />}
  </>
  if (message.status === 'insufficient_basis') return <>
    <p className="my-2 text-14 leading-[1.6]">{message.generator_status === 'no_supported_claims' ? 'Encontrei fontes, mas não consegui confirmar uma resposta com elas.' : 'Não encontrei suporte suficiente nas fontes consultadas para responder com segurança.'}</p>
    {message.nearest_topics?.length > 0 && <p className="my-2 text-14 leading-[1.6]">Fontes próximas: {message.nearest_topics.join(' · ')}</p>}
  </>
  return <>
    {message.claims.length > 0
      ? <div>{message.claims.map((claim, index) => <ClaimLine key={index} claim={claim} index={index} citations={message.citations} numbers={numbers} onCitation={onCitation} />)}</div>
      : <p className="my-2 text-14 leading-[1.6]">Encontrei estes trechos para você conferir. Ainda não há resposta redigida por um modelo generativo.</p>}
    {cited.length > 0 && <SourceList title="Fontes citadas" items={cited} numbers={numbers} savedLaws={savedLaws} onCitation={onCitation} onAddLaw={onAddLaw} />}
    {consulted.length > 0 && <SourceList title={cited.length > 0 ? 'Também consultadas' : undefined} items={consulted} numbers={numbers} muted={cited.length > 0} full={message.claims.length === 0} savedLaws={savedLaws} onCitation={onCitation} onAddLaw={onAddLaw} />}
  </>
}

// Também usada, esmaecida, para a pergunta que ainda aguarda resposta.
export function QuestionBubble({ question, mode, pending }: { question: string; mode: ChatMode; pending?: boolean }) {
  return <div className={`ml-7 rounded-r-md border-l-3 border-navy bg-surface-2 px-[13px] py-2.5 ${pending ? 'opacity-60 blur-[0.6px]' : ''}`}>
    <small className="text-12 font-bold tracking-[.05em] text-muted">{mode === 'situacao' ? 'SITUAÇÃO' : 'PERGUNTA'}</small>
    <p className="mt-1 text-14 leading-[1.55] wrap-anywhere">{question}</p>
  </div>
}

export function ChatMessage({ message, vote, savedLaws, onCitation, onAddLaw, onVote }: Props) {
  const down = message.generator_status === 'unavailable'
  const incomplete = message.status === 'answered' && message.retrieval?.incomplete
  const style = statusStyle[down || incomplete ? 'insufficient_basis' : message.status]
  const feedbackButton = 'min-h-6 min-w-6 rounded-lg border border-border-strong bg-white px-2 py-[5px] text-12 text-muted disabled:opacity-60'
  return <article className="flex min-w-0 flex-col gap-2">
    <QuestionBubble question={message.question} mode={message.mode} />
    <div className={`min-w-0 border-l-4 py-0.5 pl-3.5 wrap-anywhere ${style.answer}`}>
      <span className={`flex items-center gap-[7px] text-14 font-bold ${style.label}`}><span aria-hidden="true">{style.icon}</span>{down ? 'Sistema indisponível' : messageLabel(message)}</span>
      {incomplete && <p className="my-2 text-14 leading-[1.6]"><strong>Resposta incompleta:</strong> parte do texto não passou na conferência das fontes e foi retirada. Leia o trecho citado inteiro ou pergunte de novo.</p>}
      {message.wording_warning && <p className="my-2 rounded-md border border-amber-line bg-amber-bg px-2.5 py-2 text-14 leading-[1.6] text-amber"><strong>Atenção:</strong> {message.wording_warning}</p>}
      <Answer message={message} savedLaws={savedLaws} onCitation={onCitation} onAddLaw={onAddLaw} />
      {message.generator_status === 'validated' && <p className={foot}>Texto gerado por IA; confira os trechos usados em cada afirmação.</p>}
      <p className={foot}>Escopo: {scopeLabel[message.scope] ?? scopeLabel.case} · {message.notice}</p>
    </div>
    <div className="flex flex-wrap items-center gap-[5px] text-12 text-muted" aria-label="Avaliar utilidade">
      <button className={feedbackButton} onClick={() => onVote('useful')} disabled={Boolean(vote)}>Útil</button>
      <button className={feedbackButton} onClick={() => onVote('not_useful')} disabled={Boolean(vote)}>Não útil</button>
      {vote && <small className="text-navy-2">Obrigado.</small>}
    </div>
  </article>
}
