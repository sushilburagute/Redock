import { CheckCircle, WarningCircle } from '@phosphor-icons/react'
import { useToast } from '../lib/toast'

export function Toasts() {
  const toast = useToast()
  return (
    <div role="status" className="pointer-events-none fixed inset-x-0 bottom-12 z-[3000] grid place-items-center">
      {toast && (
        <p key={toast.id} className="flex max-w-[80vw] animate-pop items-center gap-2 rounded-lg border border-line-strong bg-surface-2 px-3 py-2 type-ui text-fg shadow-[0_8px_24px_rgba(0,0,0,0.28)]">
          {toast.wrong ? <WarningCircle weight="fill" className="shrink-0 text-danger" /> : <CheckCircle weight="fill" className="shrink-0 text-success" />}
          {toast.text}
        </p>
      )}
    </div>
  )
}
