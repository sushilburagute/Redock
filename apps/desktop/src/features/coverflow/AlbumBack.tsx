import { Play, X } from '@phosphor-icons/react'
import { useEffect, useMemo, useRef } from 'react'
import { usePlayer } from '../../components/playerContext'
import { MenuButton } from '../../components/SongMenu'
import { Visualizer } from '../../components/Visualizer'
import { Button } from '../../components/ui/button'
import { cn } from '../../lib/cn'
import { length, songs as songCount } from '../../lib/format'
import { sortSongs, type Group } from '../../lib/songs'

/**
 * The other side of the cover: its songs. It turns over together with the front. Until
 * then it faces away instead of being hidden, so the browser has it drawn and ready.
 */
export function AlbumBack({ album, open, onClose }: { album: Group; open: boolean; onClose: () => void }) {
  const player = usePlayer()
  const list = useRef<HTMLUListElement>(null)
  const songs = useMemo(() => sortSongs(album.songs, { key: 'album', down: false }), [album])
  const playable = songs.filter((song) => song.in_library)
  const year = songs.find((song) => song.year)?.year
  const total = songs.reduce((sum, song) => sum + song.duration_ms, 0)
  useEffect(() => { if (open) list.current?.querySelector('button')?.focus({ preventScroll: true }) }, [open])

  const move = (by: number) => {
    const rows = [...(list.current?.querySelectorAll('button') ?? [])]
    rows[rows.indexOf(document.activeElement as HTMLButtonElement) + by]?.focus()
  }
  return (
    // eslint-disable-next-line jsx-a11y/no-static-element-interactions -- keys for the buttons inside
    <div
      data-album-back
      inert={!open}
      onKeyDown={(event) => {
        if (event.key === 'Escape') onClose()
        const by = { ArrowDown: 1, ArrowUp: -1 }[event.key]
        if (!by) return
        event.preventDefault()
        move(by)
      }}
      className={cn('absolute top-[calc(50%-var(--cover)*0.58)] left-[calc(50%-var(--cover)/2)] z-[2000] flex size-(--cover) flex-col overflow-hidden border border-line-strong bg-surface-2 transition-transform will-change-transform duration-[420ms] ease-[cubic-bezier(0.3,0,0.1,1)] backface-hidden', !open && 'pointer-events-none')}
      style={{ transform: open ? undefined : 'rotateY(-180deg)' }}
    >
      <header className="flex items-center gap-2 border-b border-line-subtle py-2 pr-1.5 pl-3">
        <div className="min-w-0 flex-1">
          <h2 className="truncate type-section text-fg" title={album.name}>{album.name || 'No album'}</h2>
          <p className="truncate type-meta text-fg-tertiary">{[album.detail, year, songCount(songs.length), total > 0 && length(total)].filter(Boolean).join(', ')}</p>
        </div>
        <Button size="icon" aria-label="Play album" disabled={!playable.length} onClick={() => playable[0] && player.play(playable[0], playable)} className="rounded-full"><Play weight="fill" size={12} /></Button>
        <MenuButton label={album.name} songs={songs} name={album.name || 'No album'} className="size-7" />
        <Button variant="ghost" size="icon" aria-label="Turn back to the cover" onClick={onClose}><X size={14} /></Button>
      </header>
      <ul ref={list} aria-label={`Songs on ${album.name || 'this album'}`} className="scroll-area min-h-0 flex-1 p-1.5">
        {songs.map((song) => {
          const current = player.song?.id === song.id
          return (
            <li key={song.id}>
              <button
                type="button"
                disabled={!song.in_library}
                title={song.in_library ? undefined : 'Only on the iPod, so Redock can’t play it'}
                onClick={() => player.play(song, playable)}
                className={cn('group/row flex h-[30px] w-full items-center gap-2.5 rounded-md px-2.5 text-left type-ui -outline-offset-2 transition-colors ease-out hover:bg-surface-3 disabled:opacity-50', current ? 'text-fg' : 'text-fg-secondary')}
              >
                <span className="grid w-5 shrink-0 justify-items-end type-meta text-fg-tertiary">
                  {current ? <Visualizer bars={4} width={14} height={14} className="text-brand-strong" /> : (
                    <>
                      <span className="col-start-1 row-start-1 group-hover/row:opacity-0">{song.track_number || ''}</span>
                      <Play weight="fill" size={12} className="col-start-1 row-start-1 opacity-0 group-hover/row:opacity-100" />
                    </>
                  )}
                </span>
                <span className="min-w-0 flex-1 truncate" title={song.title}>{song.title || <em className="font-normal">No title</em>}</span>
                <span className="type-meta text-fg-tertiary">{song.duration_ms > 0 && length(song.duration_ms)}</span>
              </button>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
