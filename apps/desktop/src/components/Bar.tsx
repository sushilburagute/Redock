import { cn } from '../lib/cn'

/** How far something has come. Without a total, it only shows that work is going on. */
export function Bar({ done, total, className }: { done: number; total: number; className?: string }) {
  return (
    <div role="progressbar" aria-label="Progress" aria-valuemin={0} aria-valuemax={total || undefined} aria-valuenow={total ? done : undefined} className={cn('h-[3px] overflow-hidden rounded-[2px] bg-surface-4', className)}>
      {/* The service is asked every 700 ms, so the bar takes as long to get to what it says. */}
      {total ? <div className="h-full w-full origin-left rounded-[2px] bg-brand transition-transform duration-700 ease-linear" style={{ transform: `scaleX(${Math.min(1, done / total)})` }} /> : <div className="h-full w-1/3 animate-along rounded-[2px] bg-brand" />}
    </div>
  )
}
