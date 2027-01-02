import { CheckCircle, MagnifyingGlass } from '@phosphor-icons/react'
import { useMemo, useState, type KeyboardEvent } from 'react'
import type { BatchSummary } from '../../api/client'
import { Nothing } from '../../components/Page'
import { Input } from '../../components/ui/input'
import { cn } from '../../lib/cn'
import { ago, number } from '../../lib/format'
import { fold } from '../../lib/songs'
import { MERGED, NEEDS_YOU, STATUS, toneOf, type ChangeTone } from './status'

const ROW = 54
const TRUNK = 12
const BRANCH = 28
const INK: Record<ChangeTone, string> = { good: 'text-success', ask: 'text-brand-strong', warning: 'text-warning', bad: 'text-danger', quiet: 'text-fg-quaternary' }
const FILTERS = [['all', 'All'], ['open', 'Needs you'], ['done', 'Done']] as const
type Filter = (typeof FILTERS)[number][0]

/**
 * Every change, newest first, drawn like a source history. The straight line is the
 * library. An assistant's changes branch off it and join it again once they're approved. One
 * that is still open, or was rejected, never joins.
 */
export function ChangeLog({ batches, chosen, onChoose }: { batches: BatchSummary[]; chosen: number | null; onChoose: (id: number) => void }) {
  const [filter, setFilter] = useState<Filter>('all')
  const [query, setQuery] = useState('')
  const open = batches.filter((batch) => NEEDS_YOU.has(batch.status)).length
  const days = useMemo(() => {
    const words = fold(query)
    const found: { day: string; batches: BatchSummary[] }[] = []
    for (const batch of batches) {
      if (filter !== 'all' && NEEDS_YOU.has(batch.status) !== (filter === 'open')) continue
      if (!fold(batch.title).includes(words)) continue
      const day = dayOf(batch.created)
      const last = found.at(-1)
      if (last?.day === day) last.batches.push(batch)
      else found.push({ day, batches: [batch] })
    }
    return found
  }, [batches, filter, query])

  const onKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    const by = { ArrowDown: 1, ArrowUp: -1 }[event.key]
    if (!by) return
    const rows = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('button[data-change]')]
    const next = rows[rows.indexOf(document.activeElement as HTMLButtonElement) + by]
    if (!next) return
    event.preventDefault()
    next.focus()
    onChoose(Number(next.dataset.change))
  }

  return (
    <div className="flex min-h-0 flex-col border-r border-line-subtle">
      <div className="space-y-2 border-b border-line-subtle p-2">
        <div role="group" aria-label="Which changes to show" className="flex rounded-md bg-surface-2 p-0.5">
          {FILTERS.map(([id, label]) => (
            <button key={id} type="button" aria-pressed={filter === id} onClick={() => setFilter(id)} className={cn('h-6 flex-1 rounded-[5px] type-ui transition-colors ease-out', filter === id ? 'bg-surface-4 text-fg' : 'text-fg-tertiary hover:text-fg')}>
              {label}{id === 'open' && open > 0 && <span className="ml-1 type-meta text-brand-strong">{number(open)}</span>}
            </button>
          ))}
        </div>
        <div className="relative">
          <MagnifyingGlass size={14} className="pointer-events-none absolute top-2 left-2 text-fg-tertiary" />
          <Input type="search" aria-label="Search changes" placeholder="Search changes" value={query} onChange={(event) => setQuery(event.target.value)} className="w-full pl-7" />
        </div>
      </div>
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions -- arrow keys for the buttons inside */}
      <nav aria-label="Changes" onKeyDown={onKeyDown} className="scroll-area min-h-0 flex-1 p-1.5">
        {!days.length && <div className="p-2">{filter === 'open' && !query ? <Nothing icon={CheckCircle}>Nothing is waiting for you.</Nothing> : <Nothing icon={MagnifyingGlass}>No changes match.</Nothing>}</div>}
        {days.map(({ day, batches: found }, index) => (
          <section key={day} aria-label={day}>
            <h2 className="relative flex h-7 items-center pl-11 type-eyebrow text-fg-quaternary">
              {index > 0 && <span aria-hidden className="absolute inset-y-0 w-0.5 bg-line-strong" style={{ left: TRUNK - 1 }} />}
              {day}
            </h2>
            {found.map((batch, row) => (
              <Row key={batch.id} batch={batch} chosen={batch.id === chosen} first={index === 0 && row === 0} last={index === days.length - 1 && row === found.length - 1} onChoose={onChoose} />
            ))}
          </section>
        ))}
      </nav>
    </div>
  )
}

function Row({ batch, chosen, first, last, onChoose }: { batch: BatchSummary; chosen: boolean; first: boolean; last: boolean; onChoose: (id: number) => void }) {
  const merged = MERGED.has(batch.status)
  const branched = batch.source === 'claude' || !merged
  const tone = toneOf(batch.status)
  const x = branched ? BRANCH : TRUNK
  const middle = ROW / 2
  return (
    <button
      type="button"
      data-change={batch.id}
      aria-current={chosen}
      onClick={() => onChoose(batch.id)}
      title={batch.title}
      className={cn('flex w-full items-center rounded-md pr-2.5 text-left -outline-offset-2 transition-colors ease-out', chosen ? 'bg-surface-3' : 'hover:bg-surface-2')}
      style={{ height: ROW }}
    >
      <svg aria-hidden width={44} height={ROW} fill="none" strokeWidth={2} className="shrink-0">
        <path d={`M${TRUNK} ${first && !branched ? middle : 0}V${last ? middle : ROW}`} className="stroke-line-strong" />
        {branched && (
          <g className={cn('stroke-current', INK[tone])} strokeOpacity={0.65} strokeDasharray={merged ? undefined : '3 3'}>
            <path d={`M${TRUNK} ${last ? middle : ROW}C${TRUNK} ${middle + 10} ${BRANCH} ${ROW - 8} ${BRANCH} ${middle}`} />
            {merged && <path d={`M${BRANCH} ${middle}C${BRANCH} 8 ${TRUNK} ${middle - 10} ${TRUNK} 0`} />}
          </g>
        )}
        <circle cx={x} cy={middle} r={5} className={cn('stroke-current', INK[tone], merged && batch.status !== 'undone' ? 'fill-current' : 'fill-surface-1')} />
      </svg>
      <span className="min-w-0 flex-1">
        <span className={cn('block truncate type-ui', NEEDS_YOU.has(batch.status) ? 'font-strong text-fg' : 'text-fg-secondary', ['rejected', 'undone'].includes(batch.status) && 'text-fg-tertiary line-through')}>{batch.title}</span>
        <span className="mt-0.5 block truncate type-meta text-fg-tertiary">
          <span className={tone === 'quiet' ? undefined : INK[tone]}>{STATUS[batch.status]}</span>{batch.source === 'claude' && ', from an assistant'}, {ago(batch.finished ?? batch.created)}
        </span>
      </span>
    </button>
  )
}

function dayOf(unixSeconds: number): string {
  const date = new Date(unixSeconds * 1000)
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 86_400_000)
  return days <= 0 ? 'Today' : days === 1 ? 'Yesterday' : date.toLocaleDateString(undefined, { dateStyle: 'medium' })
}
