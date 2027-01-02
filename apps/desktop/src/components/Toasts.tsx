import { CheckCircle, WarningCircle } from '@phosphor-icons/react'
import { useState } from 'react'
import { cn } from '../lib/cn'
import { useToast } from '../lib/toast'

/** One line that stays in the page, so that a new message changes its words without starting over. */
export function Toasts() {
  const toast = useToast()
  const [last, setLast] = useState(toast)
  if (toast && toast !== last) setLast(toast)
  const shown = toast ?? last
  return (
    <div role="status" className="pointer-events-none fixed inset-x-0 bottom-12 z-[3000] grid place-items-center">
      <p className={cn('flex max-w-[80vw] items-center gap-2 rounded-lg border border-line-strong bg-surface-2 px-3 py-2 type-ui text-fg shadow-menu transition-[opacity,translate,visibility] duration-250 ease-[ease]', !toast && 'invisible translate-y-3 opacity-0 motion-reduce:translate-y-0')}>
        {shown?.wrong ? <WarningCircle weight="fill" className="shrink-0 text-danger" /> : <CheckCircle weight="fill" className="shrink-0 text-success" />}
        <span key={shown?.id}>{shown?.text}</span>
      </p>
    </div>
  )
}
