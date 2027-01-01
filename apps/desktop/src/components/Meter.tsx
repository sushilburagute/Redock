import { cn } from '../lib/cn'
import { CONTACTS } from '../lib/dock'

/** One mark for each of the 30 contacts in a dock connector. They light as songs match. */
export function Meter({ lit, color, className }: { lit: number; color: string; className?: string }) {
  return (
    <span aria-hidden className={cn('flex gap-0.5', className)}>
      {Array.from({ length: CONTACTS }, (_, mark) => (
        <span key={mark} className={cn('h-2.5 w-[3px] rounded-[1px] transition-colors', mark < lit ? color : 'bg-surface-4')} />
      ))}
    </span>
  )
}
