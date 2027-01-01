import { useVirtualizer } from '@tanstack/react-virtual'
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent } from 'react'
import type { Song } from '../api/client'
import { length, number } from '../lib/format'
import { sortSongs, type Sort, type SortKey } from '../lib/songs'
import { usePlayer } from './playerContext'
import { Where } from './Where'

const ROW = 34
const COLUMNS = 'grid grid-cols-[0.75rem_minmax(0,5fr)_minmax(0,4fr)_minmax(0,4fr)_3.75rem_3.5rem_4.75rem_1.75rem] items-center gap-x-3 px-5'
const COLUMNS_IN_ALBUM = 'grid grid-cols-[2.25rem_minmax(0,5fr)_minmax(0,4fr)_3.75rem_3.5rem_4.75rem_1.75rem] items-center gap-x-3 px-5'

/**
 * A long list of songs. Arrow keys move, Shift extends, Ctrl+A takes all, Enter plays.
 * Only the visible rows exist.
 */
export function SongTable({ songs, label, inAlbum = false, onSelect }: {
  songs: Song[]
  label: string
  inAlbum?: boolean
  /** Called with the chosen songs. Without it, only one can be chosen at a time. */
  onSelect?: (songs: Song[]) => void
}) {
  const [sort, setSort] = useState<Sort>({ key: 'album', down: false })
  const [active, setActive] = useState<string | null>(null)
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set())
  const anchor = useRef(0)
  const sorted = useMemo(() => sortSongs(songs, sort), [songs, sort])
  const scroller = useRef<HTMLDivElement>(null)
  const id = useId()
  const player = usePlayer()
  // eslint-disable-next-line react-hooks/incompatible-library -- nothing memoized reads it
  const rows = useVirtualizer({
    count: sorted.length,
    getScrollElement: () => scroller.current,
    estimateSize: () => ROW,
    overscan: 12,
  })

  useEffect(() => {
    if (scroller.current) scroller.current.scrollTop = 0
  }, [sort, songs])

  const choose = (next: number, how: 'one' | 'extend' | 'toggle') => {
    const song = sorted[next]
    if (!song) return
    setActive(song.id)
    let ids: Set<string>
    if (how === 'extend' && onSelect) {
      const [from, to] = [Math.min(anchor.current, next), Math.max(anchor.current, next)]
      ids = new Set(sorted.slice(from, to + 1).map((s) => s.id))
    } else {
      anchor.current = next
      ids = how === 'toggle' && onSelect ? new Set(chosen) : new Set([song.id])
      if (how === 'toggle' && onSelect && !ids.delete(song.id)) ids.add(song.id)
    }
    report(ids)
  }
  const report = (ids: Set<string>) => {
    setChosen(ids)
    onSelect?.(sorted.filter((song) => ids.has(song.id)))
  }
  const onClick = (event: MouseEvent, index: number) =>
    choose(index, event.shiftKey ? 'extend' : event.ctrlKey || event.metaKey ? 'toggle' : 'one')

  const position = sorted.findIndex((song) => song.id === active)
  const onKeyDown = (event: KeyboardEvent) => {
    const page = Math.floor((scroller.current?.clientHeight ?? 0) / ROW) - 1
    const target = {
      ArrowDown: position + 1,
      ArrowUp: position - 1,
      PageDown: position + page,
      PageUp: position - page,
      Home: 0,
      End: sorted.length - 1,
    }[event.key]
    const current = sorted[position]
    if (target !== undefined) {
      event.preventDefault()
      const next = Math.max(0, Math.min(sorted.length - 1, target))
      choose(next, event.shiftKey ? 'extend' : 'one')
      rows.scrollToIndex(next)
    } else if (event.key.toLowerCase() === 'a' && (event.ctrlKey || event.metaKey) && onSelect) {
      event.preventDefault()
      report(new Set(sorted.map((song) => song.id)))
    } else if (event.key === 'Enter' && current) {
      event.preventDefault()
      player.play(current)
    }
  }

  const columns = inAlbum ? COLUMNS_IN_ALBUM : COLUMNS
  const heading = (key: SortKey, name: string, end = false) => (
    <button
      type="button"
      onClick={() => setSort({ key, down: sort.key === key && !sort.down })}
      aria-label={`Sort by ${name.toLowerCase()}`}
      aria-pressed={sort.key === key}
      className={`truncate py-1.5 hover:text-ink ${end ? 'text-right' : 'text-left'} ${sort.key === key ? 'font-semibold text-ink' : ''}`}
    >
      {name}
      {sort.key === key && key !== 'album' && <span aria-hidden>{sort.down ? ' ▾' : ' ▴'}</span>}
    </button>
  )

  return (
    <div className="narrow flex min-h-0 flex-1 flex-col">
      <div className={`${columns} border-b border-line text-sm text-ink-soft`} style={{ scrollbarGutter: 'stable' }}>
        {inAlbum ? heading('album', 'No.', true) : <span />}
        {heading('title', 'Title')}
        {heading('artist', 'Artist')}
        {!inAlbum && heading('album', 'Album')}
        {heading('duration_ms', 'Length', true)}
        {heading('plays', 'Plays', true)}
        {heading('rating', 'Rating')}
        <span />
      </div>
      <div
        ref={scroller}
        role="listbox"
        aria-label={label}
        aria-multiselectable={Boolean(onSelect)}
        aria-activedescendant={position >= 0 ? `${id}-${active}` : undefined}
        tabIndex={0}
        onKeyDown={onKeyDown}
        className={`scroll-area group min-h-0 flex-1 -outline-offset-2 ${position >= 0 ? 'outline-none' : ''}`}
      >
        <div style={{ height: rows.getTotalSize() }} className="relative">
          {rows.getVirtualItems().map((row) => {
            const song = sorted[row.index]
            if (!song) return null
            const selected = chosen.has(song.id)
            const playing = player.song?.id === song.id
            const soft = selected ? 'text-ink-soft group-focus:text-inherit' : 'text-ink-soft'
            return (
              // eslint-disable-next-line jsx-a11y/click-events-have-key-events -- keys are handled by the list
              <div
                key={song.id}
                id={`${id}-${song.id}`}
                role="option"
                tabIndex={-1}
                aria-selected={selected}
                aria-posinset={row.index + 1}
                aria-setsize={sorted.length}
                onClick={(event) => onClick(event, row.index)}
                onDoubleClick={() => player.play(song)}
                style={{ height: ROW, transform: `translateY(${row.start}px)` }}
                className={`${columns} absolute inset-x-0 top-0 ${selected ? 'bg-lit-dim group-focus:bg-lit group-focus:text-lit-ink' : 'hover:bg-face-alt'} ${playing ? 'font-semibold' : ''}`}
              >
                <span className={`text-right ${soft}`}>{playing ? '♪' : inAlbum && song.track_number > 0 ? song.track_number : ''}</span>
                <Name text={song.title} missing={song.problem ? fileName(song) : 'No title'} selected={selected} />
                <Name text={song.artist} missing={song.problem ? song.problem : 'No artist'} selected={selected} />
                {!inAlbum && <Name text={song.album} missing={song.problem ? '' : 'No album'} selected={selected} />}
                <span className={`text-right ${soft}`}>{song.duration_ms > 0 && length(song.duration_ms)}</span>
                <span className={`text-right ${soft}`}>{song.plays > 0 && number(song.plays)}</span>
                <Stars rating={song.rating} />
                <Where song={song} />
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

const fileName = (song: Song) => song.path.split('/').at(-1) ?? ''

function Name({ text, missing, selected }: { text: string; missing: string; selected: boolean }) {
  return text.trim() ? (
    <span className="truncate" title={text}>{text}</span>
  ) : (
    <span className={`truncate text-hold ${selected ? 'group-focus:text-inherit' : ''}`} title={missing}>{missing}</span>
  )
}

function Stars({ rating }: { rating: number }) {
  const stars = Math.round(rating / 20)
  return stars > 0 ? <span role="img" aria-label={`${stars} of 5 stars`} className="tracking-tight">{'★'.repeat(stars)}</span> : <span />
}
