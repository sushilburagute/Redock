import { DeviceMobile, HardDrives } from '@phosphor-icons/react'
import type { Song } from '../api/client'

const WORDS = { both: 'In your library and on the iPod', library: 'Only in your library', ipod: 'Only on the iPod' }

/** Marks the songs that are in one place only. Most are in both, and need no mark. */
export function Where({ song }: { song: Song }) {
  const place = song.in_library ? (song.on_ipod ? 'both' : 'library') : 'ipod'
  const Icon = place === 'library' ? HardDrives : DeviceMobile
  return (
    <span role="img" aria-label={WORDS[place]} title={WORDS[place]} className="grid size-3.5 place-items-center text-fg-tertiary">
      {place !== 'both' && <Icon size={14} />}
    </span>
  )
}
