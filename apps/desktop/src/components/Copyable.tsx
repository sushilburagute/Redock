import { Check, Copy } from '@phosphor-icons/react'
import { useState } from 'react'
import { Button } from './ui/button'

/** Something to paste elsewhere. `hide` is the part that isn't shown, such as a key. */
export function Copyable({ label, value, hide }: { label: string; value: string; hide?: string }) {
  const [copied, setCopied] = useState(false)
  const shown = hide ? value.replace(hide, '•'.repeat(16)) : value
  return (
    <span className="mt-2 flex items-center gap-2">
      <code aria-label={label} className="min-w-0 flex-1 overflow-x-auto rounded-md border border-line bg-surface-2 px-2.5 py-[5px] type-mono whitespace-pre text-fg select-text">{shown}</code>
      <Button
        variant="secondary"
        aria-label={`Copy ${label.toLowerCase()}`}
        onClick={() => {
          void navigator.clipboard.writeText(value).then(() => {
            setCopied(true)
            setTimeout(() => setCopied(false), 2000)
          })
        }}
      >
        {copied ? <Check weight="bold" size={14} className="text-success" /> : <Copy size={14} />}
        {copied ? 'Copied' : 'Copy'}
      </Button>
    </span>
  )
}
