import { useState, type FormEvent } from 'react'
import { Modal } from '../../components/Modal'
import { deleteAccount } from '../../lib/api'

export function DeleteAccountDialog({ token, onDeleted, onClose }: { token: string; onDeleted: () => void; onClose: () => void }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try { await deleteAccount(token, password); onDeleted() }
    catch (cause) { setError((cause as Error).message); setBusy(false) }
  }

  return <Modal locked={busy} id="delete-account-title" overline="EXCLUIR CONTA" title="Excluir sua conta do Nomos" width="w-[min(calc(100%-30px),520px)]" describedBy="delete-account-warning" onClose={onClose}>
    <p id="delete-account-warning" className="my-3 text-14 leading-[1.6]">
      Isso apaga de vez seu acesso e todos os seus casos, com documentos, chats, leis salvas e perfis, para todos que têm acesso a eles. Não dá para desfazer.
    </p>
    <form onSubmit={submit}>
      <label className="my-4 block text-14 font-bold">Digite sua senha para confirmar
        <input data-autofocus className="mt-1.5 block w-full rounded-md border border-border-strong bg-white p-3 text-ink" type="password" autoComplete="current-password" required disabled={busy} value={password} onChange={event => setPassword(event.target.value)} />
      </label>
      {error && <p role="alert" className="my-2 text-14 text-red">{error}</p>}
      <div className="mt-4 mb-1 flex flex-wrap justify-end gap-2.5">
        <button type="button" className="min-h-11 rounded-md border border-border-strong px-4 text-14 font-semibold text-navy disabled:opacity-60" disabled={busy} onClick={event => event.currentTarget.closest('dialog')?.close()}>Cancelar</button>
        <button type="submit" className="min-h-11 rounded-md bg-red px-4 text-14 font-semibold text-white disabled:opacity-60" disabled={busy}>{busy ? 'Excluindo…' : 'Excluir conta'}</button>
      </div>
    </form>
  </Modal>
}
