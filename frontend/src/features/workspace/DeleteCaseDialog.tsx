import { Modal } from '../../components/Modal'
import type { Case } from '../../lib/types'

type Props = { item: Case; busy: boolean; onConfirm: () => void; onClose: () => void }

export function DeleteCaseDialog({ item, busy, onConfirm, onClose }: Props) {
  // Enquanto exclui, não fecha: fechar daria a impressão de ter cancelado uma exclusão que segue no servidor.
  return <Modal locked={busy} id="delete-case-title" overline="EXCLUIR CASO" title={`nº ${item.number} · ${item.title}`} width="w-[min(calc(100%-30px),520px)]" describedBy="delete-case-warning" onClose={onClose}>
    <p id="delete-case-warning" className="my-3 text-14 leading-[1.6]">
      Isso apaga de vez os documentos, as perguntas, as leis salvas e o perfil deste caso, para todos que têm acesso. Não dá para desfazer.
    </p>
    {/* Foco inicial em "Cancelar": Enter por engano não apaga nada. */}
    <form method="dialog" className="mt-4 mb-1 flex flex-wrap justify-end gap-2.5">
      <button data-autofocus className="min-h-11 rounded-md border border-border-strong px-4 text-14 font-semibold text-navy disabled:opacity-60" disabled={busy}>Cancelar</button>
      <button type="button" className="min-h-11 rounded-md bg-red px-4 text-14 font-semibold text-white disabled:opacity-60" disabled={busy} onClick={onConfirm}>
        {busy ? 'Excluindo…' : 'Excluir caso'}
      </button>
    </form>
  </Modal>
}
