import { useState, type FormEvent } from 'react'
import { BrandMark } from '../components/Brand'
import { Overline } from '../components/Overline'
import { useTitle } from '../hooks/a11y'
import { login } from '../lib/api'

const input = 'mt-1.5 block w-full rounded-md border border-border-strong bg-white p-3 text-ink'

export function LoginPage({ onLogin }: { onLogin: (token: string, remember: boolean) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [remember, setRemember] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useTitle('Entrar · Nomos')

  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try { onLogin(await login(email, password, remember), remember) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Falha no acesso.') }
    finally { setBusy(false) }
  }

  return <main className="grid min-h-screen place-items-center bg-[linear-gradient(125deg,var(--color-navy-dark)_0_42%,var(--color-paper)_42%)] p-5">
    <form className="w-[min(100%,440px)] rounded-lg border border-border bg-surface p-9 shadow-[0_18px_48px_var(--color-shadow)]" onSubmit={submit}>
      <div className="mb-[38px] flex items-center gap-3">
        <BrandMark />
        <div className="flex flex-col"><strong className="text-20 text-navy">Nomos</strong><small className="text-muted">Copiloto Jurídico</small></div>
      </div>
      <Overline>ACESSO AO ESPAÇO DE TRABALHO</Overline>
      <h1 className="my-2 font-serif text-28">Entrar</h1>
      <p className="mb-[27px] text-14 leading-normal text-muted">Consulte a legislação e trabalhe em casos privados com fontes rastreáveis.</p>
      <label className="my-4 block text-14 font-bold">E-mail<input className={input} type="email" autoComplete="off" required value={email} onChange={event => setEmail(event.target.value)} /></label>
      <label className="my-4 block text-14 font-bold">Senha<input className={input} type={showPassword ? 'text' : 'password'} autoComplete="off" required value={password} onChange={event => setPassword(event.target.value)} /></label>
      <label className="-mt-2 mb-4 flex items-center gap-2 text-14 text-muted"><input type="checkbox" checked={showPassword} onChange={event => setShowPassword(event.target.checked)} />Mostrar senha</label>
      <label className="-mt-2 mb-4 flex items-center gap-2 text-14 text-muted"><input type="checkbox" checked={remember} onChange={event => setRemember(event.target.checked)} />Lembrar meu login por 30 dias</label>
      {error && <p role="alert" className="my-2 text-red">{error}</p>}
      <button className="mt-2 mb-[18px] w-full rounded-md bg-navy p-3 font-bold text-white" type="submit" disabled={busy}>{busy ? 'Entrando…' : 'Entrar no Nomos'}</button>
      <small className="text-muted">O acesso é criado pelo administrador do ambiente.</small>
    </form>
  </main>
}
