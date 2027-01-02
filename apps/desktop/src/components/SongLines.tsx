import { Play } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import type { Song } from '../api/client'
import { Cover } from './Cover'
import { usePlayer } from './playerContext'

/** A short list of songs with covers, each with one thing to say about it. */
export function SongLines({ songs, say, empty }: { songs: Song[]; say: (song: Song) => ReactNode; empty: string }) {
  const player = usePlayer()
  if (!songs.length) return <p className="type-body text-fg-tertiary italic">{empty}</p>
  return (
    <ul className="-mx-1.5">
      {songs.map((song) => (
        <li key={song.id} className="group/line flex items-center gap-2.5 rounded-md px-1.5 py-1 hover:bg-surface-3">
          <span className="relative shrink-0">
            <Cover song={song} size={32} />
            {song.in_library && (
              <button type="button" aria-label={`Play ${song.title}`} onClick={() => player.play(song, songs)} className="absolute inset-0 grid place-items-center rounded-[4px] bg-over-cover text-on-cover opacity-0 transition-opacity group-hover/line:opacity-100 focus-visible:opacity-100">
                <Play weight="fill" size={12} />
              </button>
            )}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate type-ui text-fg" title={song.title}>{song.title || 'No title'}</span>
            <span className="block truncate type-meta text-fg-tertiary">{song.artist || 'No artist'}</span>
          </span>
          <span className="shrink-0 type-meta text-fg-tertiary">{say(song)}</span>
        </li>
      ))}
    </ul>
  )
}
