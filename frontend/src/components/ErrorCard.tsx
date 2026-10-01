type Props = { title: string; message: string; action: string; onAction: () => void; className?: string }

export function ErrorCard({ title, message, action, onAction, className = '' }: Props) {
  return <div className={`rounded-md border border-red-line bg-red-bg p-[13px] text-14 ${className}`} role="alert">
    <strong>{title}</strong>
    <p className="my-[5px]">{message}</p>
    <button className="rounded-sm border border-red bg-white px-2.5 py-[7px] text-12 text-red" onClick={onAction}>{action}</button>
  </div>
}
