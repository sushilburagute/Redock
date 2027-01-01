import { useId, type KeyboardEvent, type ReactNode } from 'react'
import { number } from '../lib/format'

export interface Tab<T extends string> {
  id: T
  label: string
  count?: number
}

/** One choice of several views, moved through with the arrow keys. */
export function Tabs<T extends string>({ label, tabs, value, onChange, children }: {
  label: string
  tabs: Tab<T>[]
  value: T
  onChange: (id: T) => void
  children: ReactNode
}) {
  const id = useId()
  const move = (event: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!step) return
    event.preventDefault()
    const next = tabs[(tabs.findIndex((tab) => tab.id === value) + step + tabs.length) % tabs.length]
    if (!next) return
    onChange(next.id)
    document.getElementById(`${id}-${next.id}`)?.focus()
  }
  return (
    <>
      {/* eslint-disable-next-line jsx-a11y/interactive-supports-focus -- focus sits on the selected tab */}
      <div role="tablist" aria-label={label} onKeyDown={move} className="flex gap-1 border-b border-line px-5">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            id={`${id}-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={tab.id === value}
            aria-controls={`${id}-panel`}
            tabIndex={tab.id === value ? 0 : -1}
            onClick={() => onChange(tab.id)}
            className={`-mb-px border-b-[3px] px-2 pt-1 pb-1.5 ${tab.id === value ? 'border-lit font-semibold' : 'border-transparent text-ink-soft hover:text-ink'}`}
          >
            {tab.label}
            {tab.count !== undefined && <span className="ml-1.5 font-normal text-ink-soft">{number(tab.count)}</span>}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-${value}`} className="flex min-h-0 flex-1 flex-col">
        {children}
      </div>
    </>
  )
}
