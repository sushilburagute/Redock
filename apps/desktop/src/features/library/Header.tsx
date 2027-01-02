import { Play, Shuffle } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import type { Song } from '../../api/client'
import { Cover } from '../../components/Cover'
import { useCoverColor } from '../../components/coverColor'
import { usePlayer } from '../../components/playerContext'
import { MenuButton } from '../../components/SongMenu'
import { Button } from '../../components/ui/button'
import { cn } from '../../lib/cn'
import { shuffled, sortSongs } from '../../lib/songs'

/** The top of an album or an artist: what it is, and what can be done with all of it. */
export function Header({ name, songs, size, above, children }: { name: string; songs: Song[]; size: number; above?: ReactNode; children: ReactNode }) {
  const player = usePlayer()
  const playable = sortSongs(songs, { key: 'album', down: false }).filter((song) => song.in_library && !song.problem)
  const play = (list: Song[]) => { if (list[0]) player.play(list[0], list) }
  const pictured = songs.find((song) => song.has_artwork && song.in_library)
  const color = useCoverColor(pictured)
  return (
    <header style={color} className={cn('flex shrink-0 items-end gap-4 px-4 pt-4 pb-3 transition-colors duration-300', color && 'mb-3 cover-wash')}>
      <Cover song={pictured} size={size} />
      <div className="min-w-0 flex-1">
        {above}
        <h1 className="line-clamp-2 type-title text-fg">{name}</h1>
        <div className="mt-0.5 truncate type-meta text-fg-tertiary">{children}</div>
        <div className="mt-3 flex items-center gap-1.5">
          <Button size="sm" disabled={!playable.length} onClick={() => play(playable)}><Play weight="fill" size={12} />Play</Button>
          <Button variant="secondary" size="sm" disabled={playable.length < 2} onClick={() => play(shuffled(playable))}><Shuffle size={14} />Shuffle</Button>
          <MenuButton label={name} songs={songs} name={name} className="size-[26px]" />
        </div>
      </div>
    </header>
  )
}
