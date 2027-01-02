import { useVirtualizer } from '@tanstack/react-virtual'
import { Play } from '@phosphor-icons/react'
import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Cover } from '../../components/Cover'
import { usePlayer } from '../../components/playerContext'
import { MenuButton } from '../../components/SongMenu'
import { useSongMenu } from '../../components/songMenuContext'
import { sortSongs, type Group } from '../../lib/songs'

export interface Section {
  title?: string
  albums: Group[]
}

const SMALLEST = 150
const GAP = 16
const WORDS = 48
const HEADING = 40

const inOrder = (album: Group) => sortSongs(album.songs, { key: 'album', down: false }).filter((song) => song.in_library && !song.problem)

/** Albums as covers, in as many columns as fit. Only the visible rows exist. */
export function AlbumGrid({ sections, label, say, onOpen }: { sections: Section[]; label: string; /** A second line to show under the name. */ say: (album: Group) => string; onOpen: (album: Group) => void }) {
  const scroller = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const element = scroller.current
    if (!element) return
    const observer = new ResizeObserver(() => setWidth(element.clientWidth - 32))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  const columns = Math.max(2, Math.floor((width + GAP) / (SMALLEST + GAP)))
  const size = Math.floor((width - GAP * (columns - 1)) / columns)
  const rows = useMemo(() => sections.flatMap(({ title, albums }): (string | Group[])[] => [
    ...(title && albums.length ? [title] : []),
    ...Array.from({ length: Math.ceil(albums.length / columns) }, (_, row) => albums.slice(row * columns, (row + 1) * columns)),
  ]), [sections, columns])
  // eslint-disable-next-line react-hooks/incompatible-library -- nothing memoized reads it
  const lines = useVirtualizer({
    count: width ? rows.length : 0,
    getScrollElement: () => scroller.current,
    estimateSize: (index) => (typeof rows[index] === 'string' ? HEADING : size + WORDS + GAP),
    overscan: 2,
  })
  // Sizes are worked out from the width, so they're all wrong once that changes.
  useLayoutEffect(() => lines.measure(), [lines, size, rows])

  return (
    <div ref={scroller} className="scroll-area min-h-0 flex-1 px-4 pt-4">
      <div role="list" aria-label={label} style={{ height: lines.getTotalSize() }} className="relative">
        {lines.getVirtualItems().map((line) => {
          const row = rows[line.index]
          const style = { transform: `translateY(${line.start}px)`, gridTemplateColumns: `repeat(${columns}, ${size}px)`, gap: GAP }
          if (typeof row === 'string') return <h2 key={line.key} style={style} className="absolute inset-x-0 top-0 type-section text-fg">{row}</h2>
          return (
            <div key={line.key} role="presentation" style={style} className="absolute inset-x-0 top-0 grid">
              {row?.map((album) => <Tile key={album.key} album={album} size={size} line={say(album)} onOpen={onOpen} />)}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function Tile({ album, size, line, onOpen }: { album: Group; size: number; line: string; onOpen: (album: Group) => void }) {
  const player = usePlayer()
  const openMenu = useSongMenu()
  const name = album.name || 'No album'
  const songs = inOrder(album)
  const what = { songs: album.songs, name }
  return (
    <div role="listitem" onContextMenu={(event) => { event.preventDefault(); openMenu(what, event) }} className="group/tile relative min-w-0">
      <button type="button" aria-label={`${name} by ${album.detail || 'no artist'}`} onClick={() => onOpen(album)} className="block w-full rounded-[4px] text-left">
        <span className="block transition-opacity group-hover/tile:opacity-85"><Cover song={album.songs.find((song) => song.has_artwork && song.in_library)} size={size} /></span>
        <span className="mt-2 block truncate type-ui text-fg" title={name}>{name}</span>
        <span className="block truncate type-meta text-fg-tertiary" title={line}>{line}</span>
      </button>
      <div className="pointer-events-none absolute inset-x-2 flex items-end justify-between opacity-0 transition-opacity group-focus-within/tile:opacity-100 group-hover/tile:opacity-100" style={{ top: size - 40 }}>
        <button type="button" aria-label={`Play ${name}`} disabled={!songs.length} onClick={() => { if (songs[0]) player.play(songs[0], songs) }} className="pointer-events-auto grid size-8 place-items-center rounded-full bg-brand text-brand-foreground hover:bg-brand-hover disabled:hidden"><Play weight="fill" size={14} /></button>
        <MenuButton label={name} {...what} className="pointer-events-auto ml-auto size-8 rounded-full bg-over-cover text-on-cover hover:bg-over-cover-hover hover:text-on-cover" />
      </div>
    </div>
  )
}
