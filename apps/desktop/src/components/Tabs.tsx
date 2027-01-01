import type { Icon } from '@phosphor-icons/react'
import { Tabs as Primitive } from 'radix-ui'
import type { ReactNode } from 'react'
import { number } from '../lib/format'

export interface Tab<T extends string> {
  id: T
  label: string
  icon?: Icon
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
  return (
    <Primitive.Root value={value} onValueChange={(next) => onChange(next as T)} className="flex min-h-0 flex-1 flex-col">
      <Primitive.List aria-label={label} className="flex h-[38px] shrink-0 items-center overflow-x-auto border-b border-line-subtle px-3 @min-[50rem]:gap-0.5 @min-[50rem]:px-2.5">
        {tabs.map((tab) => (
          <Primitive.Trigger
            key={tab.id}
            value={tab.id}
            className="flex h-[26px] shrink-0 items-center gap-1 rounded-md px-1 -outline-offset-2 @min-[50rem]:gap-1.5 @min-[50rem]:px-2 type-ui text-fg-tertiary transition-colors ease-out hover:text-fg data-[state=active]:bg-surface-3 data-[state=active]:text-fg"
          >
            {tab.icon && <tab.icon size={14} weight={tab.id === value ? 'fill' : 'regular'} className="shrink-0" />}
            {tab.label}
            {tab.count !== undefined && <span className="type-meta text-fg-tertiary">{number(tab.count)}</span>}
          </Primitive.Trigger>
        ))}
      </Primitive.List>
      <Primitive.Content value={value} tabIndex={-1} className="flex min-h-0 flex-1 flex-col outline-none">
        {children}
      </Primitive.Content>
    </Primitive.Root>
  )
}
