// href="#main" sobrescreveria o roteador por hash, então o foco vai direto para o alvo.
export function SkipLink() {
  return <a
    className="fixed -top-[60px] left-2 z-100 rounded-sm bg-white px-3.5 py-2.5 font-bold text-navy no-underline focus:top-2"
    href="#main"
    onClick={event => { event.preventDefault(); document.getElementById('main')?.focus() }}
  >Pular para o conteúdo</a>
}
