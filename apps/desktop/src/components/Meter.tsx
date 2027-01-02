import { cn } from '../lib/cn'
import { CONTACTS } from '../lib/dock'

const marks = Array.from({ length: CONTACTS }, (_, mark) => mark)
const MARK = 'h-2.5 w-[3px] rounded-[1px]'

/** One mark for each of the 30 contacts in a dock connector. They light as songs match, one after another if they should `fill`, or in turn while `waiting`. */
export function Meter({ lit = 0, color = 'bg-fg-secondary', waiting = false, fill = false, className }: { lit?: number; color?: string; waiting?: boolean; fill?: boolean; className?: string }) {
  return (
    <span aria-hidden className={cn('relative flex w-fit gap-0.5', className)}>
      {marks.map((mark) => <span key={mark} className={cn(MARK, 'transition-colors', mark < lit && !fill ? color : 'bg-surface-4')} />)}
      {(waiting || fill) && <i className={cn('absolute inset-0 flex gap-[inherit]', waiting ? 'animate-sweep' : 'animate-fill')}>{marks.map((mark) => <span key={mark} className={cn(MARK, (waiting || mark < lit) && color)} />)}</i>}
    </span>
  )
}
