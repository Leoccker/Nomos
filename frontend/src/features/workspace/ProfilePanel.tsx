import { useEffect, useState, type FormEvent } from 'react'
import { json, request } from '../../lib/api'
import type { CaseProfile } from '../../lib/types'

type Props = { token: string; caseId: string; canEdit: boolean; onError: (message: string) => void }

const empty: CaseProfile = { client_name: '', opposing_party: '', area: '', process_number: '', notes: '' }
const areas = ['Cível', 'Consumidor', 'Família', 'Trabalhista', 'Previdenciário', 'Penal', 'Tributário', 'Administrativo', 'Constitucional', 'Empresarial']
const fields: { key: Exclude<keyof CaseProfile, 'notes'>; label: string; max: number }[] = [
  { key: 'client_name', label: 'Cliente', max: 180 },
  { key: 'opposing_party', label: 'Parte contrária', max: 180 },
  { key: 'area', label: 'Área do caso', max: 80 },
  { key: 'process_number', label: 'Nº do processo', max: 60 },
]
const input = 'w-full rounded-md border border-border-strong bg-white p-[11px] text-14 disabled:bg-surface-2'

// Perfil do caso (cliente, área etc.); só o dono edita, os demais membros apenas leem.
export function ProfilePanel({ token, caseId, canEdit, onError }: Props) {
  const [profile, setProfile] = useState<CaseProfile | null>(null)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    request<CaseProfile>(token, `/api/v1/cases/${caseId}/perfil`).then(setProfile).catch(cause => { setProfile(empty); onError(cause.message) })
  }, [token, caseId])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!profile) return
    setBusy(true); setSaved(false); onError('')
    try { setProfile(await request<CaseProfile>(token, `/api/v1/cases/${caseId}/perfil`, { method: 'PUT', ...json(profile) })); setSaved(true) }
    catch (cause) { onError((cause as Error).message) }
    finally { setBusy(false) }
  }

  const change = (key: keyof CaseProfile, value: string) => { setSaved(false); setProfile(current => current && { ...current, [key]: value }) }

  if (!profile) return <p className="text-12 text-muted">Carregando perfil…</p>
  return <form className="rounded-md border border-border bg-surface px-5 py-[18px]" aria-label="Perfil do caso" onSubmit={submit}>
    <h2 className="mb-3 text-14 text-navy-dark">Perfil do caso</h2>
    <div className="grid grid-cols-2 gap-3 max-mobile:grid-cols-1">
      {fields.map(field => <label key={field.key} className="flex flex-col gap-1 text-12 text-muted">{field.label}
        <input className={input} disabled={!canEdit} maxLength={field.max} list={field.key === 'area' ? 'case-areas' : undefined} value={profile[field.key]} onChange={event => change(field.key, event.target.value)} />
      </label>)}
    </div>
    <datalist id="case-areas">{areas.map(area => <option key={area} value={area} />)}</datalist>
    <label className="mt-3 flex flex-col gap-1 text-12 text-muted">Observações
      <textarea className={`${input} min-h-[96px] resize-y`} disabled={!canEdit} maxLength={4000} value={profile.notes} onChange={event => change('notes', event.target.value)} />
    </label>
    <div className="mt-3 flex items-center gap-3">
      {canEdit && <button className="rounded-md bg-navy px-3.5 py-[11px] text-12 font-bold text-white" type="submit" disabled={busy}>Salvar perfil</button>}
      <span className="text-12 text-muted" role="status">{saved ? 'Perfil salvo.' : canEdit ? '' : 'Somente o dono do caso pode editar o perfil.'}</span>
    </div>
    <p className="mt-2.5 text-12 leading-[1.5] text-muted">Os dados do perfil ficam criptografados e não são enviados ao copiloto.</p>
  </form>
}
