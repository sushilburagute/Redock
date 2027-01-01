import { cn } from '../lib/cn'

const SITE = 'https://sush.dev'

/** Who made Redock, written the way sush.dev writes it. Opens the site in the browser. */
export function Signature({ className }: { className?: string }) {
  return (
    <a
      href={SITE}
      target="_blank"
      rel="noreferrer"
      aria-label="sush.dev, opens in your browser"
      onClick={(event) => {
        if (!('__TAURI_INTERNALS__' in window)) return
        event.preventDefault()
        void import('@tauri-apps/plugin-opener').then(({ openUrl }) => openUrl(SITE))
      }}
      className={cn('rounded-[4px] type-mono text-[12px] text-fg-tertiary transition-colors ease-out hover:text-fg', className)}
    >
      <span className="text-fg-quaternary">{'// '}</span>sush.dev
    </a>
  )
}
