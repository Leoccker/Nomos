// Larguras das linhas de carregamento, como no layout original.
const shapes = {
  reader: ['h-6 w-[30%]', 'w-[90%]', 'w-[80%]', 'w-[95%]', 'w-[68%]'],
  list: ['w-[85%]', 'w-[65%]', 'w-[85%]', 'w-[65%]', 'w-[85%]'],
}

export function Skeleton({ variant, label }: { variant: keyof typeof shapes; label: string }) {
  return <div className="flex flex-col gap-3" aria-label={label}>
    {shapes[variant].map((shape, index) => <i key={index} className={`block h-3.5 animate-pulse rounded-sm bg-skeleton ${shape}`} />)}
  </div>
}
