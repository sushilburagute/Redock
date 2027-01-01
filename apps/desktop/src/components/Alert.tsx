import { CheckCircle, Info, Warning, WarningCircle } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { cn } from '../lib/cn'

const TONES = {
  error: { icon: WarningCircle, look: 'border-danger/30 bg-danger/8', ink: 'text-danger' },
  warning: { icon: Warning, look: 'border-warning/30 bg-warning/8', ink: 'text-warning' },
  success: { icon: CheckCircle, look: 'border-success/30 bg-success/8', ink: 'text-success' },
  info: { icon: Info, look: 'border-line bg-surface-2', ink: 'text-fg-tertiary' },
}
export type Tone = keyof typeof TONES

/** Something the owner should know. The icon says the same as the colour does. */
export function Alert({ tone, className, children }: { tone: Tone; className?: string; children: ReactNode }) {
  const { icon: Icon, look, ink } = TONES[tone]
  return (
    <div role={tone === 'error' || tone === 'warning' ? 'alert' : 'status'} className={cn('flex items-start gap-2 rounded-md border px-3 py-2 type-body', look, className)}>
      <Icon weight="fill" className={cn('mt-[3px] shrink-0', ink)} />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}
