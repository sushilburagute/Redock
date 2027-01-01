import { useState, type ReactNode } from 'react'
import { cn } from '../lib/cn'
import { number } from '../lib/format'

export function Card({ title, note, className, children }: { title: string; note?: ReactNode; className?: string; children: ReactNode }) {
  return (
    <section aria-label={title} className={cn('flex min-w-0 flex-col rounded-lg border border-line bg-surface-2 p-4', className)}>
      <h2 className="type-section text-fg">{title}</h2>
      {note && <p className="mt-0.5 type-meta text-fg-tertiary">{note}</p>}
      <div className="mt-3 flex-1">{children}</div>
    </section>
  )
}

export function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="min-w-0 rounded-lg border border-line bg-surface-2 px-4 py-3">
      <p className="truncate type-meta text-fg-tertiary">{label}</p>
      <p className="mt-1 truncate text-[20px] leading-6 font-strong tracking-[-0.02em] text-fg">{value}</p>
      {note && <p className="mt-0.5 truncate type-meta text-fg-tertiary" title={note}>{note}</p>}
    </div>
  )
}

export interface Bar {
  key: string
  name: string
  value: number
  shown?: string
}

/** Amounts side by side, each with its number written out. */
export function BarList({ bars, empty = 'Nothing to show yet' }: { bars: Bar[]; empty?: string }) {
  const most = Math.max(1, ...bars.map((bar) => bar.value))
  if (!bars.length) return <p className="type-body text-fg-tertiary italic">{empty}</p>
  return (
    <ul className="space-y-2.5">
      {bars.map((bar) => (
        <li key={bar.key}>
          <p className="flex justify-between gap-3 type-ui">
            <span className="truncate text-fg-secondary" title={bar.name}>{bar.name}</span>
            <span className="shrink-0 type-meta text-fg-tertiary">{bar.shown ?? number(bar.value)}</span>
          </p>
          <span aria-hidden className="mt-1 block h-1.5 rounded-r-[3px] bg-chart-1" style={{ width: `${Math.max(0.5, (bar.value / most) * 100)}%` }} />
        </li>
      ))}
    </ul>
  )
}

/** Amounts over time, or in some other order. Pointing at a column reads it out. */
export function Columns({ bars, unit, label }: { bars: Bar[]; unit: (value: number) => string; label: string }) {
  const [at, setAt] = useState<number | null>(null)
  const most = Math.max(1, ...bars.map((bar) => bar.value))
  const top = bars.findIndex((bar) => bar.value === most)
  const read = bars[at ?? top]
  // Names are left out where they'd run into each other.
  const every = Math.ceil(bars.length / 7)
  return (
    <div>
      <p aria-hidden className="type-meta text-fg-tertiary">{read && <><span className="text-fg">{unit(read.value)}</span> {read.name}{at === null && ', the most'}</>}</p>
      <div aria-hidden className="mt-2 flex h-32 items-stretch gap-0.5 border-b border-line" onPointerLeave={() => setAt(null)}>
        {bars.map((bar, index) => (
          <span key={bar.key} onPointerEnter={() => setAt(index)} className="flex min-w-0 flex-1 items-end justify-center">
            <span className={cn('w-full max-w-6 rounded-t-[4px] bg-chart-1 transition-opacity', at !== null && at !== index && 'opacity-45')} style={{ height: bar.value ? `max(2px, ${(bar.value / most) * 100}%)` : 0 }} />
          </span>
        ))}
      </div>
      <div aria-hidden className="mt-1.5 flex gap-0.5 type-meta text-fg-tertiary">
        {bars.map((bar, index) => <span key={bar.key} className="min-w-0 flex-1 text-center whitespace-nowrap">{index % every === 0 ? (bar.shown ?? bar.name) : ''}</span>)}
      </div>
      <table className="sr-only">
        <caption>{label}</caption>
        <tbody>{bars.map((bar) => <tr key={bar.key}><th scope="row">{bar.name}</th><td>{unit(bar.value)}</td></tr>)}</tbody>
      </table>
    </div>
  )
}

export interface Part {
  key: string
  name: string
  value: number
  shown: string
  color: string
  onClick?: () => void
}

/** The parts of a whole, with a key that names and counts each one. */
export function Parts({ parts, label }: { parts: Part[]; label: string }) {
  const total = Math.max(1, parts.reduce((sum, part) => sum + part.value, 0))
  return (
    <div>
      <div role="img" aria-label={`${label}: ${parts.map((part) => `${part.name} ${part.shown}`).join(', ')}`} className="flex h-3 gap-0.5 overflow-hidden rounded-[4px]">
        {parts.filter((part) => part.value > 0).map((part) => <span key={part.key} title={`${part.name}: ${part.shown}`} className={cn('min-w-[3px]', part.color)} style={{ flexGrow: part.value / total, flexBasis: 0 }} />)}
      </div>
      <ul className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 type-meta">
        {parts.map((part) => {
          const words = <><span aria-hidden className={cn('size-2 rounded-[2px]', part.color)} /><span className="text-fg-secondary">{part.name}</span> <span className="text-fg-tertiary">{part.shown}</span></>
          return (
            <li key={part.key}>
              {part.onClick ? <button type="button" onClick={part.onClick} className="flex items-center gap-1.5 rounded-[3px] underline-offset-2 hover:underline">{words}</button> : <span className="flex items-center gap-1.5">{words}</span>}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
