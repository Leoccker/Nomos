export function BrandMark({ small = false }: { small?: boolean }) {
  return <span className={`grid flex-none place-items-center rounded-md bg-white font-bold text-navy-dark ${small ? 'size-[27px] text-14' : 'size-8 text-16'}`}>N</span>
}

export function BrandCopy({ className = '' }: { className?: string }) {
  return <div className={`flex flex-col ${className}`}>
    <strong className="text-16 leading-[1.2]">Nomos</strong>
    <span className="text-12 text-on-dark-muted">Copiloto Jurídico</span>
  </div>
}
