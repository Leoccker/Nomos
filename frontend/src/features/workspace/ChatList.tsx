import type { Chat } from '../../lib/types'

type Props = { chats: Chat[]; chatId: string | null; canDelete: boolean; onOpen: (id: string) => void; onDelete: (chat: Chat) => void }

export function ChatList({ chats, chatId, canDelete, onOpen, onDelete }: Props) {
  if (chats.length === 0) return <p className="my-3 text-center text-12 text-muted">Nenhum chat salvo neste caso.</p>
  return <ul className="flex flex-col gap-1.5" aria-label="Chats salvos">
    {chats.map(chat => <li key={chat.id} className={`flex items-stretch rounded-md border ${chat.id === chatId ? 'border-navy bg-blue-bg' : 'border-hairline bg-white'}`}>
      <button className="min-w-0 flex-1 px-3 py-2.5 text-left" aria-current={chat.id === chatId ? 'true' : undefined} onClick={() => onOpen(chat.id)}>
        <strong className="line-clamp-2 text-14 leading-[1.4] font-semibold wrap-anywhere text-navy-dark">{chat.title}</strong>
        <small className="mt-[3px] block text-12 text-muted">{new Date(chat.updated_at).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })}</small>
      </button>
      {canDelete && <button className="min-w-11 flex-none rounded-r-[calc(var(--radius-md)-1px)] px-3 text-12 font-semibold text-red hover:bg-red-bg" aria-label={`Excluir chat: ${chat.title}`} onClick={() => onDelete(chat)}>Excluir</button>}
    </li>)}
  </ul>
}
