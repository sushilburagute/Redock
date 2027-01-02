import { AppWindow, ArrowClockwise, ArrowCircleUp, Plugs, WarningCircle, type Icon } from '@phosphor-icons/react'
import { Empty, Pane } from '../../components/Page'
import { Button } from '../../components/ui/button'

const inApp = '__TAURI_INTERNALS__' in window

interface Reason {
  icon: Icon
  title: string
  text: string
  /** Starting again can't help. */
  final?: boolean
}

/** What the service and the app give as the reason, in words. */
const REASONS: Record<string, Reason> = {
  already_running: { icon: AppWindow, title: 'Redock is already open', text: 'Switch to its other window. If you can’t find one, wait a few seconds for it to close, then try again.' },
  port_in_use: { icon: Plugs, title: 'Another program is in the way', text: 'It’s using the address Redock needs (port 47600). Close that program, then try again.' },
  newer_data: { icon: ArrowCircleUp, title: 'This Redock is too old for your data', text: 'A newer Redock saved it, and this one can’t open it. Nothing was changed. Install the newest version.', final: true },
  not_in_app: { icon: AppWindow, title: 'This page needs the Redock app', text: 'It only works inside it. Open Redock instead.', final: true },
}
const UNKNOWN: Reason = { icon: WarningCircle, title: 'Redock couldn’t start', text: 'Your music and iPod aren’t affected. Try again, and restart your computer if that doesn’t help.' }

/** `reason` is one of the above. Anything longer is already written for the owner. */
export function CannotStart({ reason, onRetry }: { reason: string; onRetry: () => void }) {
  const { icon, title, text, final } = REASONS[reason] ?? (reason.includes(' ') ? { ...UNKNOWN, text: reason } : UNKNOWN)
  const close = () => void import('@tauri-apps/api/window').then(({ getCurrentWindow }) => getCurrentWindow().close())
  return (
    <div className="flex min-h-0 flex-1 flex-col p-1.5 pt-0">
      <Pane>
        <Empty
          heading="h1"
          tone="wrong"
          icon={icon}
          title={title}
          action={final ? inApp && <Button variant="secondary" onClick={close}>Close Redock</Button> : <Button onClick={onRetry}><ArrowClockwise size={14} />Try again</Button>}
        >
          {text}
        </Empty>
      </Pane>
    </div>
  )
}
