import type { ReactNode } from 'react'
import { Modal } from '../../components/Modal'

type Props = { what: 'caso' | 'chat' | 'documento'; title: string; busy: boolean; onConfirm: () => void; onClose: () => void; children: ReactNode }

export function DeleteDialog({ what, title, busy, onConfirm, onClose, children }: Props) {
  // Enquanto exclui, não fecha: fechar daria a impressão de ter cancelado uma exclusão que segue no servidor.
  return <Modal locked={busy} id="delete-title" overline={`EXCLUIR ${what.toUpperCase()}`} title={title} width="w-[min(calc(100%-30px),520px)]" describedBy="delete-warning" onClose={onClose}>
    <p id="delete-warning" className="my-3 text-14 leading-[1.6]">{children}</p>
    {/* Foco inicial em "Cancelar": Enter por engano não apaga nada. */}
    <form method="dialog" className="mt-4 mb-1 flex flex-wrap justify-end gap-2.5">
      <button data-autofocus className="min-h-11 rounded-md border border-border-strong px-4 text-14 font-semibold text-navy disabled:opacity-60" disabled={busy}>Cancelar</button>
      <button type="button" className="min-h-11 rounded-md bg-red px-4 text-14 font-semibold text-white disabled:opacity-60" disabled={busy} onClick={onConfirm}>
        {busy ? 'Excluindo…' : `Excluir ${what}`}
      </button>
    </form>
  </Modal>
}
