import { useState, type FormEvent } from 'react'
import { BrandMark, BrandName } from '../components/Brand'
import { useTitle } from '../hooks/a11y'
import { login } from '../lib/api'

const input = 'mt-1.5 block w-full rounded-md border border-border-strong bg-white p-3 text-ink'

export function LoginPage({ onLogin }: { onLogin: (token: string) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useTitle('Entrar · Nomos')

  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError('')
    try { onLogin(await login(email, password)) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Falha no acesso.') }
    finally { setBusy(false) }
  }

  return <main className="grid min-h-screen grid-cols-[minmax(0,9fr)_minmax(0,7fr)] bg-surface max-tablet:grid-cols-1 max-tablet:grid-rows-[auto_1fr]">
    <div className="flex flex-col justify-between gap-10 bg-navy px-[clamp(20px,5vw,72px)] py-16 text-white max-tablet:py-5">
      <div className="flex items-center gap-2.5"><BrandMark className="size-11 max-tablet:size-7" /><BrandName className="text-[52px] max-tablet:text-28" /></div>
      <figure className="m-0 max-tablet:hidden">
        <blockquote className="font-serif text-[clamp(28px,3.2vw,44px)] leading-[1.7]">O consumidor pode <mark className="bg-highlight py-0.5 text-ink">desistir do contrato, no prazo de 7&nbsp;dias</mark> a contar de sua assinatura […]</blockquote>
        <figcaption className="mt-10 text-16">Código de Defesa do Consumidor, art. 49</figcaption>
      </figure>
    </div>
    <form className="mx-auto w-full max-w-[480px] self-center px-5 py-9 max-tablet:self-start" onSubmit={submit}>
      <h1 className="mb-2.5 text-28">Entrar</h1>
      <p className="mb-6 leading-normal text-muted">Consulte a legislação e trabalhe em casos privados com fontes rastreáveis.</p>
      <label className="my-4 block text-14 font-bold">E-mail<input className={input} type="email" autoComplete="off" required value={email} onChange={event => setEmail(event.target.value)} /></label>
      <label className="my-4 block text-14 font-bold">Senha<input className={input} type={showPassword ? 'text' : 'password'} autoComplete="off" required value={password} onChange={event => setPassword(event.target.value)} /></label>
      <label className="-mt-2 mb-4 flex items-center gap-2 text-14 text-muted"><input type="checkbox" checked={showPassword} onChange={event => setShowPassword(event.target.checked)} />Mostrar senha</label>
      {error && <p role="alert" className="my-2 text-red">{error}</p>}
      <button className="mt-2 mb-[18px] w-full rounded-md bg-navy p-3 font-bold text-white" type="submit" disabled={busy}>{busy ? 'Entrando…' : 'Entrar no Nomos'}</button>
      <small className="text-muted">O acesso é criado pelo administrador do ambiente.</small>
    </form>
  </main>
}
