import { AUTHOR } from '../lib/links'

/** Who made Redock, written the way sush.dev and the app write it. */
export function Signature({ className = '' }: { className?: string }) {
  return (
    <a href={AUTHOR} className={`rounded-sm font-mono text-xs text-fg-tertiary transition-colors ease-out hover:text-fg ${className}`}>
      <span aria-hidden>{'// '}</span>sush.dev
    </a>
  )
}
