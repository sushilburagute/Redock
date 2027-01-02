import { WarningCircle } from '@phosphor-icons/react'
import { Button } from '../../components/ui/button'

/** The service stopped answering. It floats above the page, so that nothing on it moves. */
export function Lost({ message, busy, onRestart }: { message: string; busy: boolean; onRestart: () => void }) {
  return (
    <div role="alert" className="fixed bottom-11 left-1/2 z-30 flex w-max max-w-[min(36rem,90vw)] -translate-x-1/2 animate-fade items-center gap-3 rounded-[10px] border border-line-strong bg-surface-2 py-2.5 pr-2.5 pl-3.5 shadow-card">
      <WarningCircle weight="fill" className="shrink-0 text-danger" />
      <p className="type-body text-fg">{message}</p>
      <Button size="sm" disabled={busy} onClick={onRestart}>{busy ? 'Restarting' : 'Restart'}</Button>
    </div>
  )
}
