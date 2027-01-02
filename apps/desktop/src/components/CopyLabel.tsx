import { Check, Copy } from '@phosphor-icons/react'
import { cn } from '../lib/cn'

const ONE = 'col-start-1 row-start-1 flex items-center justify-center gap-1.5'

/** Both words take up the same place, so the button never changes its width. */
export function CopyLabel({ copied }: { copied: boolean }) {
  return (
    <span className="grid">
      <span className={cn(ONE, copied && 'invisible')}><Copy size={14} />Copy</span>
      <span className={cn(ONE, !copied && 'invisible')}><Check size={14} weight="bold" />Copied</span>
    </span>
  )
}
