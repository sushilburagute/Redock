import { ChartBarHorizontal, ChartPieSlice } from '@phosphor-icons/react'
import { useState, type PointerEvent, type ReactNode } from 'react'
import { cn } from '../lib/cn'
import { number } from '../lib/format'

export function Card({ title, note, actions, className, children }: { title: string; note?: ReactNode; actions?: ReactNode; className?: string; children: ReactNode }) {
  return (
    <section aria-label={title} className={cn('flex min-w-0 flex-col rounded-lg border border-line bg-surface-2 p-4', className)}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <h2 className="type-section text-fg">{title}</h2>
          {note && <p className="mt-0.5 type-meta text-fg-tertiary">{note}</p>}
        </div>
        {actions}
      </div>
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

/** One for each kind, in this order, and the last for everything else. Written out so Tailwind finds them. */
const KINDS = [
  { fill: 'fill-chart-1', bg: 'bg-chart-1' },
  { fill: 'fill-chart-2', bg: 'bg-chart-2' },
  { fill: 'fill-chart-3', bg: 'bg-chart-3' },
  { fill: 'fill-chart-4', bg: 'bg-chart-4' },
  { fill: 'fill-chart-5', bg: 'bg-chart-5' },
]
const REST = { fill: 'fill-chart-other', bg: 'bg-chart-other' }
/** More kinds than this can't be told apart at a glance, so the rest become one. */
export const MOST_KINDS = KINDS.length

const percent = (part: number, whole: number) => {
  const share = (part / Math.max(1, whole)) * 100
  return share > 0 && share < 1 ? '<1%' : `${Math.round(share)}%`
}

/** An arc of a ring from one turn to another, where 0 is the top and 1 is all the way round. */
function arc(from: number, to: number, outer: number, inner: number): string {
  // A whole ring starts and ends in the same place, which draws nothing. Stop just short.
  const end = Math.min(to, from + 0.9999)
  const at = (turn: number, radius: number) => `${(50 + radius * Math.sin(turn * 2 * Math.PI)).toFixed(3)} ${(50 - radius * Math.cos(turn * 2 * Math.PI)).toFixed(3)}`
  const far = end - from > 0.5 ? 1 : 0
  return `M${at(from, outer)}A${outer} ${outer} 0 ${far} 1 ${at(end, outer)}L${at(end, inner)}A${inner} ${inner} 0 ${far} 0 ${at(from, inner)}Z`
}

/** The parts of a whole as a pie, with every part named and counted beside it. `main` picks the parts that get a colour, in order. */
export function Pie({ bars, main = bars.slice(0, MOST_KINDS).map((bar) => bar.key), unit, label }: { bars: Bar[]; main?: string[]; unit: (value: number) => string; label: string }) {
  const [at, setAt] = useState<string | null>(null)
  const total = bars.reduce((sum, bar) => sum + bar.value, 0)
  const rest = bars.filter((bar) => !main.includes(bar.key) && bar.value > 0)
  const parts = [
    ...main.flatMap((key, index) => bars.filter((bar) => bar.key === key).map((bar) => ({ ...bar, ...(KINDS[index] ?? REST) }))),
    ...(rest.length ? [{ key: 'rest', name: rest.length === 1 ? (rest[0]?.name ?? '') : `${number(rest.length)} more`, value: rest.reduce((sum, bar) => sum + bar.value, 0), ...REST }] : []),
  ].filter((part) => part.value > 0)
  const slices = parts.map((part, index) => {
    const from = parts.slice(0, index).reduce((sum, one) => sum + one.value, 0) / Math.max(1, total)
    return { ...part, from, to: from + part.value / Math.max(1, total) }
  })
  const shown = parts.find((part) => part.key === at)
  if (!parts.length) return <p className="type-body text-fg-tertiary italic">Nothing to show yet</p>
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-4" onPointerLeave={() => setAt(null)}>
      <div aria-hidden className="relative size-40 shrink-0">
        <svg viewBox="0 0 100 100" className="size-full">
          {slices.map((slice) => (
            <path key={slice.key} d={arc(slice.from, slice.to, 49, 31)} onPointerEnter={() => setAt(slice.key)} strokeWidth={slices.length > 1 ? 1.25 : 0} className={cn('stroke-surface-2 transition-opacity', slice.fill, at !== null && at !== slice.key && 'opacity-35')} />
          ))}
        </svg>
        <p className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-[18px] leading-6 font-strong tracking-[-0.02em] text-fg">{shown ? percent(shown.value, total) : number(total)}</span>
          <span className="max-w-[5.25rem] truncate type-meta text-fg-tertiary">{shown ? shown.name : 'in all'}</span>
        </p>
      </div>
      <table className="min-w-[11rem] flex-1 type-ui">
        <caption className="sr-only">{label}</caption>
        <tbody>
          {parts.map((part) => (
            <tr key={part.key} onPointerEnter={() => setAt(part.key)} className={cn('transition-opacity', at !== null && at !== part.key && 'opacity-55')}>
              <th scope="row" className="w-full max-w-0 py-1 text-left font-ui text-fg-secondary">
                <span className="flex items-center gap-2"><span aria-hidden className={cn('size-2 shrink-0 rounded-[2px]', part.bg)} /><span className="truncate" title={part.name}>{part.name}</span></span>
              </th>
              <td className="py-1 pl-3 text-right type-meta whitespace-nowrap text-fg-tertiary">{unit(part.value)}</td>
              <td className="w-10 py-1 pl-3 text-right type-meta text-fg">{percent(part.value, total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const FORMS = [['pie', 'Pie chart', ChartPieSlice], ['bars', 'Bar chart', ChartBarHorizontal]] as const

/** A card that shows its parts as a pie or as bars. The choice is kept for each card. */
export function Breakdown({ id, title, note, bars, main, unit, most = 8 }: { id: string; title: string; note?: string; bars: Bar[]; main?: string[]; unit: (value: number) => string; /** How many bars to show. */ most?: number }) {
  const saved = `chart-${id}`
  const [form, setForm] = useState(() => (localStorage.getItem(saved) === 'bars' ? 'bars' : 'pie'))
  return (
    <Card
      title={title}
      note={note}
      actions={
        <div role="group" aria-label={`Show ${title.toLowerCase()} as`} className="flex shrink-0 gap-0.5 rounded-md border border-line bg-fill p-0.5">
          {FORMS.map(([one, label, Icon]) => (
            <button key={one} type="button" aria-label={label} title={label} aria-pressed={form === one} onClick={() => { localStorage.setItem(saved, one); setForm(one) }} className={cn('grid h-5 w-6 place-items-center rounded-[4px] transition-colors ease-out', form === one ? 'bg-surface-4 text-fg' : 'text-fg-tertiary hover:text-fg')}>
              <Icon size={14} weight={form === one ? 'fill' : 'regular'} />
            </button>
          ))}
        </div>
      }
    >
      {form === 'pie' ? <Pie bars={bars} main={main} unit={unit} label={title} /> : <BarList bars={bars.filter((bar) => bar.value > 0).slice(0, most).map((bar) => ({ ...bar, shown: unit(bar.value) }))} />}
    </Card>
  )
}

/** Columns split into kinds. `kinds` are named in the order of each column's values, and one past them is the rest. */
export function Stacked({ columns, kinds, unit, label }: { columns: { key: string; name: string; values: number[] }[]; kinds: string[]; unit: (value: number) => string; label: string }) {
  const [at, setAt] = useState<number | null>(null)
  const sums = columns.map((column) => column.values.reduce((sum, value) => sum + value, 0))
  const most = Math.max(1, ...sums)
  const shown = at ?? sums.indexOf(most)
  const read = columns[shown]
  const names = [...kinds, 'Others']
  const looks = names.map((_, index) => (index < kinds.length ? (KINDS[index] ?? REST) : REST))
  const every = Math.ceil(columns.length / 10)
  return (
    <div>
      <p aria-hidden className="type-meta text-fg-tertiary">{read && <><span className="text-fg">{unit(sums[shown] ?? 0)}</span> from the {read.name}{at === null && ', the most'}</>}</p>
      <div aria-hidden className="mt-2 flex h-40 items-stretch gap-0.5 border-b border-line" onPointerLeave={() => setAt(null)}>
        {columns.map((column, index) => (
          <span key={column.key} onPointerEnter={() => setAt(index)} className={cn('flex min-w-0 flex-1 items-end justify-center transition-opacity', at !== null && at !== index && 'opacity-45')}>
            <span className="flex w-full max-w-6 flex-col-reverse gap-0.5 overflow-hidden rounded-t-[4px]" style={{ height: `${((sums[index] ?? 0) / most) * 100}%` }}>
              {column.values.map((value, kind) => value > 0 && <span key={names[kind]} className={cn('min-h-px', looks[kind]?.bg)} style={{ flexGrow: value, flexBasis: 0 }} />)}
            </span>
          </span>
        ))}
      </div>
      <div aria-hidden className="mt-1.5 flex gap-0.5 type-meta text-fg-tertiary">
        {columns.map((column, index) => <span key={column.key} className="min-w-0 flex-1 text-center whitespace-nowrap">{index % every === 0 ? column.name : ''}</span>)}
      </div>
      <ul aria-hidden className="mt-3 flex flex-wrap gap-x-4 gap-y-1 type-meta">
        {names.map((name, kind) => <li key={name} className="flex items-center gap-1.5"><span className={cn('size-2 rounded-[2px]', looks[kind]?.bg)} /><span className="text-fg-secondary">{name}</span><span className="text-fg-tertiary">{number(read?.values[kind] ?? 0)}</span></li>)}
      </ul>
      <table className="sr-only">
        <caption>{label}</caption>
        <thead><tr><td />{names.map((name) => <th key={name} scope="col">{name}</th>)}</tr></thead>
        <tbody>{columns.map((column) => <tr key={column.key}><th scope="row">{column.name}</th>{column.values.map((value, kind) => <td key={names[kind]}>{number(value)}</td>)}</tr>)}</tbody>
      </table>
    </div>
  )
}

/** A total as it grew. Pointing anywhere reads out the nearest moment. */
export function Area({ bars, unit, label }: { bars: Bar[]; unit: (value: number) => string; label: string }) {
  const [at, setAt] = useState<number | null>(null)
  const last = bars.length - 1
  const most = Math.max(1, ...bars.map((bar) => bar.value))
  const shown = Math.min(at ?? last, last)
  const read = bars[shown]
  const x = (index: number) => (last ? (index / last) * 100 : 100)
  // A little room above, so the line isn't cut in half at its highest.
  const y = (value: number) => 100 - (value / most) * 96
  const line = bars.map((bar, index) => `${index ? 'L' : 'M'}${x(index).toFixed(2)} ${y(bar.value).toFixed(2)}`).join('')
  const point = (event: PointerEvent<HTMLDivElement>) => {
    const { left, width } = event.currentTarget.getBoundingClientRect()
    setAt(Math.max(0, Math.min(last, Math.round(((event.clientX - left) / width) * last))))
  }
  return (
    <div>
      <p aria-hidden className="type-meta text-fg-tertiary">{read && <><span className="text-fg">{unit(read.value)}</span> {read.name}</>}</p>
      <div aria-hidden className="relative mt-2 h-40 border-b border-line" onPointerMove={point} onPointerLeave={() => setAt(null)}>
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible">
          <path d={`${line}L100 100L0 100Z`} className="fill-chart-1/12" />
          <path d={line} fill="none" strokeWidth={2} strokeLinejoin="round" vectorEffect="non-scaling-stroke" className="stroke-chart-1" />
        </svg>
        {read && (
          <>
            {at !== null && <span className="absolute inset-y-0 w-px bg-line-strong" style={{ left: `${x(shown)}%` }} />}
            <span className="absolute size-2.5 -translate-1/2 rounded-full border-2 border-surface-2 bg-chart-1" style={{ left: `${x(shown)}%`, top: `${y(read.value)}%` }} />
          </>
        )}
      </div>
      <p aria-hidden className="mt-1.5 flex justify-between type-meta text-fg-tertiary"><span>{bars[0]?.shown}</span><span>{bars[Math.floor(last / 2)]?.shown}</span><span>{bars[last]?.shown}</span></p>
      <table className="sr-only">
        <caption>{label}</caption>
        <tbody>{bars.map((bar) => <tr key={bar.key}><th scope="row">{bar.name}</th><td>{unit(bar.value)}</td></tr>)}</tbody>
      </table>
    </div>
  )
}
