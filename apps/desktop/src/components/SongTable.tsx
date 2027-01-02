import { useVirtualizer } from '@tanstack/react-virtual'
import { CaretDown, CaretUp, Check, DotsThreeVertical, Play, Star } from '@phosphor-icons/react'
import { memo, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent } from 'react'
import type { Song } from '../api/client'
import { cn } from '../lib/cn'
import { ago, length, number } from '../lib/format'
import { sortSongs, type Sort, type SortKey } from '../lib/songs'
import { Cover } from './Cover'
import { usePlayer } from './playerContext'
import { useSongMenu } from './songMenuContext'
import { Checkbox } from './ui/check'
import { Visualizer } from './Visualizer'
import { RowWave } from './Waveform'
import { Where } from './Where'

// Each step up in width adds a column. Names matter more when there isn't room for both.
const GRID = 'grid items-center gap-x-3 px-3'
const COLUMNS = {
  list: `${GRID} grid-cols-[var(--lead)_minmax(0,5fr)_minmax(0,4fr)_minmax(0,4fr)_3.25rem_3rem_0.875rem_1.375rem] @min-[44rem]/songs:grid-cols-[var(--lead)_minmax(0,5fr)_minmax(0,4fr)_minmax(0,4fr)_6rem_3.25rem_3rem_0.875rem_1.375rem] @min-[58rem]/songs:grid-cols-[var(--lead)_minmax(0,5fr)_minmax(0,4fr)_minmax(0,4fr)_8rem_3.25rem_3rem_4rem_0.875rem_1.375rem]`,
  album: `${GRID} grid-cols-[var(--lead)_minmax(0,5fr)_minmax(0,4fr)_3.25rem_3rem_0.875rem_1.375rem] @min-[44rem]/songs:grid-cols-[var(--lead)_minmax(0,5fr)_minmax(0,4fr)_8rem_3.25rem_3rem_0.875rem_1.375rem] @min-[58rem]/songs:grid-cols-[var(--lead)_minmax(0,5fr)_minmax(0,4fr)_12rem_3.25rem_3rem_4rem_0.875rem_1.375rem]`,
  roomy: `${GRID} grid-cols-[var(--lead)_minmax(0,5fr)_minmax(0,3fr)_3.25rem_3rem_0.875rem_1.375rem] @min-[44rem]/songs:grid-cols-[var(--lead)_minmax(0,5fr)_minmax(0,3fr)_9rem_3.25rem_3rem_0.875rem_1.375rem] @min-[58rem]/songs:grid-cols-[var(--lead)_minmax(0,5fr)_minmax(0,3fr)_6rem_10rem_3.25rem_3rem_4rem_6rem_0.875rem_1.375rem]`,
}
const MEDIUM = 'hidden @min-[44rem]/songs:flex'
const WIDE = 'hidden @min-[58rem]/songs:flex'

/**
 * A long list of songs. A click plays one. Once any are ticked, clicks tick more instead,
 * until none are. From the keyboard, arrows move, Enter plays, Space ticks, Shift extends
 * and Ctrl+A takes all. Only the visible rows exist.
 */
export function SongTable({ songs, label, look = 'list', start = 'album', adding = false, onSelect }: {
  songs: Song[]
  label: string
  /** `album` numbers the songs of one album. `roomy` has covers and more about each song. */
  look?: keyof typeof COLUMNS
  start?: SortKey
  /** For picking songs to add: clicks only tick, and a search keeps what's ticked. */
  adding?: boolean
  /** Called with the ticked songs. Without it, there is nothing to tick. */
  onSelect?: (songs: Song[]) => void
}) {
  const ROW = look === 'roomy' ? 48 : 34
  const [sort, setSort] = useState<Sort>({ key: start, down: start === 'added' || start === 'plays' })
  const [active, setActive] = useState<string | null>(null)
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set())
  const anchor = useRef(0)
  const picked = useRef(new Map<string, Song>())
  const sorted = useMemo(() => sortSongs(songs, sort), [songs, sort])
  const scroller = useRef<HTMLDivElement>(null)
  const id = useId()
  const player = usePlayer()
  const openMenu = useSongMenu()
  // eslint-disable-next-line react-hooks/incompatible-library -- nothing memoized reads it
  const rows = useVirtualizer({
    count: sorted.length,
    getScrollElement: () => scroller.current,
    estimateSize: () => ROW,
    overscan: 8,
  })

  useEffect(() => {
    if (scroller.current) scroller.current.scrollTop = 0
  }, [sort, songs])

  const report = (ids: Set<string>) => {
    setChosen(ids)
    const here = sorted.filter((song) => ids.has(song.id))
    if (!adding) return onSelect?.(here)
    const kept = [...picked.current.values()].filter((song) => ids.has(song.id))
    picked.current = new Map([...kept, ...here].map((song) => [song.id, song]))
    onSelect?.([...picked.current.values()])
  }
  const tick = (next: number, extend: boolean) => {
    const song = sorted[next]
    if (!song) return
    setActive(song.id)
    const ids = new Set(chosen)
    if (extend) {
      const [from, to] = [Math.min(anchor.current, next), Math.max(anchor.current, next)]
      for (const one of sorted.slice(from, to + 1)) ids.add(one.id)
    } else {
      anchor.current = next
      if (!ids.delete(song.id)) ids.add(song.id)
    }
    report(ids)
  }
  const play = (song: Song) => player.play(song, sorted)
  const here = sorted.filter((song) => chosen.has(song.id)).length
  const ticking = Boolean(onSelect) && (adding || here > 0)

  const onClick = (event: MouseEvent, index: number) => {
    const song = sorted[index]
    if (!song) return
    if (onSelect && (ticking || event.shiftKey || event.ctrlKey || event.metaKey)) return tick(index, event.shiftKey)
    setActive(song.id)
    anchor.current = index
    play(song)
  }
  /** The ticked songs if this is one of them, and otherwise just this one. */
  const meant = (song: Song) => (chosen.has(song.id) && here > 1 ? { songs: sorted.filter((one) => chosen.has(one.id)), name: `${number(here)} songs` } : { songs: [song], from: sorted })

  const position = sorted.findIndex((song) => song.id === active)
  const onKeyDown = (event: KeyboardEvent) => {
    const page = Math.floor((scroller.current?.clientHeight ?? 0) / ROW) - 1
    const target = { ArrowDown: position + 1, ArrowUp: position - 1, PageDown: position + page, PageUp: position - page, Home: 0, End: sorted.length - 1 }[event.key]
    const current = sorted[position]
    if (target !== undefined) {
      event.preventDefault()
      const next = Math.max(0, Math.min(sorted.length - 1, target))
      if (event.shiftKey && onSelect) tick(next, true)
      else {
        anchor.current = next
        setActive(sorted[next]?.id ?? null)
      }
      rows.scrollToIndex(next)
    } else if (event.key.toLowerCase() === 'a' && (event.ctrlKey || event.metaKey) && onSelect) {
      event.preventDefault()
      report(everything)
    } else if (event.key === 'Escape' && here > 0 && !adding) {
      report(new Set())
    } else if (event.key === 'Enter' && current) {
      event.preventDefault()
      play(current)
    } else if (event.key === ' ' && onSelect && current) {
      event.preventDefault()
      tick(position, false)
    } else if ((event.key === 'ContextMenu' || (event.key === 'F10' && event.shiftKey)) && current) {
      event.preventDefault()
      const box = document.getElementById(`${id}-${current.id}`)?.getBoundingClientRect()
      openMenu(meant(current), { clientX: (box?.left ?? 0) + 48, clientY: box?.bottom ?? 0 })
    }
  }

  // Always the same function, so that scrolling only has to draw the rows that come in.
  const doing = useRef<Act>(() => undefined)
  useLayoutEffect(() => {
    doing.current = (what, index, event) => {
      const song = sorted[index]
      if (!song) return
      if (what === 'press') return onClick(event, index)
      if (what === 'tick') return tick(index, event.shiftKey)
      if (what === 'menu') setActive(song.id)
      openMenu(meant(song), event)
    }
  })
  const act = useCallback<Act>((what, index, event) => doing.current(what, index, event), [])

  const everything = new Set([...(adding ? chosen : []), ...sorted.map((song) => song.id)])
  const tickAll = (on: boolean) => report(on ? everything : new Set(adding ? [...chosen].filter((one) => !sorted.some((song) => song.id === one)) : []))
  const columns = COLUMNS[look]
  const heading = (key: SortKey, name: string, end = false, className = 'flex') => (
    <button
      type="button"
      onClick={() => setSort({ key, down: sort.key === key ? !sort.down : key === 'added' || key === 'plays' || key === 'rating' })}
      aria-label={`Sort by ${name.toLowerCase()}`}
      aria-pressed={sort.key === key}
      className={cn('h-7 items-center gap-1 type-eyebrow transition-colors ease-out hover:text-fg', className, end && 'justify-end', sort.key === key && 'text-fg-secondary')}
    >
      <span className="truncate">{name}</span>
      {sort.key === key && key !== 'album' && (sort.down ? <CaretDown size={10} weight="bold" className="shrink-0" /> : <CaretUp size={10} weight="bold" className="shrink-0" />)}
    </button>
  )

  return (
    <div className="@container/songs flex min-h-0 flex-1 flex-col" style={{ '--lead': onSelect ? '2.75rem' : '1.5rem' } as CSSProperties}>
      {/* The extra space on the right is the scrollbar's. */}
      <div className="shrink-0 border-b border-line-subtle py-px pr-3 pl-1.5 text-fg-quaternary">
        <div className={columns}>
          <span className="flex items-center justify-between">
            {onSelect && <Checkbox aria-label="Every song" checked={here > 0 && here === sorted.length} some={here > 0 && here < sorted.length} onChange={(event) => tickAll(event.target.checked)} />}
            {look === 'album' && heading('album', 'No.', true, 'ml-auto flex')}
          </span>
          {heading('title', 'Title')}
          {look !== 'roomy' && heading('artist', 'Artist')}
          {look !== 'album' && heading('album', 'Album')}
          {look === 'roomy' && heading('genre', 'Genre', false, WIDE)}
          <span className={MEDIUM} />
          {heading('duration_ms', 'Length', true)}
          {heading('plays', 'Plays', true)}
          {heading('rating', 'Rating', false, WIDE)}
          {look === 'roomy' && heading('added', 'Added', false, WIDE)}
          <span /><span />
        </div>
      </div>
      <div
        ref={scroller}
        role="listbox"
        aria-label={label}
        aria-multiselectable={Boolean(onSelect)}
        aria-activedescendant={position >= 0 ? `${id}-${active}` : undefined}
        tabIndex={0}
        onKeyDown={onKeyDown}
        className={cn('group min-h-0 flex-1 overflow-x-hidden overflow-y-scroll p-1.5 -outline-offset-2', position >= 0 && 'outline-none')}
      >
        <div style={{ height: rows.getTotalSize() }} className="relative">
          {rows.getVirtualItems().map((row) => {
            const song = sorted[row.index]
            if (!song) return null
            return (
              <Row
                key={song.id}
                id={`${id}-${song.id}`}
                song={song}
                index={row.index}
                count={sorted.length}
                top={row.start}
                height={ROW}
                look={look}
                from={sorted}
                tickable={Boolean(onSelect)}
                ticking={ticking}
                selected={chosen.has(song.id)}
                current={player.song?.id === song.id}
                active={song.id === active}
                act={act}
              />
            )
          })}
        </div>
      </div>
    </div>
  )
}

type Act = (what: 'press' | 'tick' | 'menu' | 'dots', index: number, event: MouseEvent) => void

const SOFT = 'text-right type-meta text-fg-tertiary'

const Row = memo(function Row({ id, song, index, count, top, height, look, from, tickable, ticking, selected, current, active, act }: {
  id: string
  song: Song
  index: number
  count: number
  top: number
  height: number
  look: keyof typeof COLUMNS
  from: Song[]
  tickable: boolean
  ticking: boolean
  selected: boolean
  current: boolean
  active: boolean
  act: Act
}) {
  return (
    // eslint-disable-next-line jsx-a11y/click-events-have-key-events -- keys are handled by the list
    <div
      id={id}
      role="option"
      tabIndex={-1}
      aria-selected={selected}
      aria-posinset={index + 1}
      aria-setsize={count}
      onClick={(event) => act('press', index, event)}
      onContextMenu={(event) => {
        event.preventDefault()
        act('menu', index, event)
      }}
      style={{ height, transform: `translateY(${top}px)` }}
      className={`${COLUMNS[look]} group/row absolute inset-x-0 top-0 rounded-md ${selected ? 'bg-brand-muted' : current ? 'bg-surface-3' : 'hover:bg-surface-2'} ${active ? 'group-focus-visible:outline-2 group-focus-visible:-outline-offset-2 group-focus-visible:outline-brand' : ''}`}
    >
      <span className="flex h-full items-center justify-between">
        {tickable && (
          // The row itself says whether it's ticked, so this is only for looking at and pressing.
          <span
            aria-hidden
            data-tick
            onClick={(event) => {
              event.stopPropagation()
              act('tick', index, event)
            }}
            className="-ml-3 grid h-full w-[38px] place-items-center"
          >
            <span className={`grid size-3.5 place-items-center rounded-[4px] border transition-colors ${selected ? 'border-brand bg-brand text-brand-foreground' : 'border-line-strong hover:border-fg-tertiary'}`}>
              {selected && <Check weight="bold" size={10} />}
            </span>
          </span>
        )}
        <span className={`${SOFT} grid flex-1 items-center justify-items-end`}>
          {current ? <Visualizer bars={4} width={14} height={14} className="text-brand-strong" /> : (
            <>
              {look === 'album' && song.track_number > 0 && <span className={`col-start-1 row-start-1 ${ticking ? '' : 'group-hover/row:opacity-0'}`}>{song.track_number}</span>}
              {!ticking && song.in_library && <Play weight="fill" size={12} className="col-start-1 row-start-1 text-fg opacity-0 group-hover/row:opacity-100" />}
            </>
          )}
        </span>
      </span>
      {look === 'roomy' ? (
        <span className="flex min-w-0 items-center gap-3">
          <Cover song={song} size={36} />
          <span className="min-w-0">
            <Name text={song.title} missing={song.problem ? fileName(song) : 'No title'} className={`block type-ui ${current ? 'text-brand-strong' : 'text-fg'}`} />
            <Name text={song.artist} missing={song.problem ?? 'No artist'} warn={Boolean(song.problem)} className="block type-meta text-fg-tertiary" />
          </span>
        </span>
      ) : (
        <>
          <Name text={song.title} missing={song.problem ? fileName(song) : 'No title'} className={`type-ui ${current ? 'text-brand-strong' : 'text-fg'}`} />
          <Name text={song.artist} missing={song.problem ?? 'No artist'} warn={Boolean(song.problem)} />
        </>
      )}
      {look !== 'album' && <Name text={song.album} missing={song.problem ? '' : 'No album'} className="text-fg-tertiary" />}
      {look === 'roomy' && <span className={`${WIDE} min-w-0`}><Name text={song.genre} missing="" className="type-meta text-fg-tertiary" /></span>}
      <RowWave song={song} from={from} className={MEDIUM} />
      <span className={SOFT}>{song.duration_ms > 0 && length(song.duration_ms)}</span>
      <span className={SOFT}>{song.plays > 0 && number(song.plays)}</span>
      <Stars rating={song.rating} />
      {look === 'roomy' && <span className={`${WIDE} type-meta whitespace-nowrap text-fg-tertiary`}>{song.added > 0 && ago(song.added)}</span>}
      <Where song={song} />
      {/* The row's menu also opens with a right click, or the keyboard's menu key. */}
      <button
        type="button"
        tabIndex={-1}
        aria-label={`Options for ${song.title}`}
        aria-haspopup="menu"
        onClick={(event) => {
          event.stopPropagation()
          act('dots', index, event)
        }}
        className="grid size-[22px] place-items-center rounded-md text-fg-tertiary opacity-0 group-hover/row:opacity-100 hover:bg-surface-4 hover:text-fg"
      >
        <DotsThreeVertical weight="bold" />
      </button>
    </div>
  )
})

const fileName = (song: Song) => song.path.split('/').at(-1) ?? ''

function Name({ text, missing, warn = false, className }: { text: string; missing: string; warn?: boolean; className?: string }) {
  return text.trim() ? (
    <span className={`truncate ${className ?? ''}`} title={text}>{text}</span>
  ) : (
    <span className={`truncate ${className?.replace(/text-fg\S*/, '') ?? ''} ${warn ? 'text-warning' : 'text-fg-tertiary italic'}`} title={missing}>{missing}</span>
  )
}

function Stars({ rating }: { rating: number }) {
  const stars = Math.round(rating / 20)
  return (
    <span className={`${WIDE} gap-px text-fg-tertiary`} {...(stars > 0 && { role: 'img', 'aria-label': `${stars} of 5 stars` })}>
      {Array.from({ length: stars }, (_, index) => <Star key={index} weight="fill" size={10} />)}
    </span>
  )
}
