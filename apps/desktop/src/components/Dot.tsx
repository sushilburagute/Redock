import { cn } from '../lib/cn'

const COLORS = { good: 'bg-success', warning: 'bg-warning', bad: 'bg-danger', off: 'bg-fg-quaternary' }

/** A light beside words that say the same thing. */
export function Dot({ state, className }: { state: keyof typeof COLORS; className?: string }) {
  return <span aria-hidden className={cn('size-1.5 shrink-0 rounded-full', COLORS[state], className)} />
}
