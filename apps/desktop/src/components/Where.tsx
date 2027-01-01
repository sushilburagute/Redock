import type { Song } from '../api/client'

const WORDS = { both: 'In your library and on the iPod', library: 'Only in your library', ipod: 'Only on the iPod' }

/** Two contacts, as in the dock: the left one is the library, the right one the iPod. */
export function Where({ song }: { song: Song }) {
  const words = WORDS[song.in_library ? (song.on_ipod ? 'both' : 'library') : 'ipod']
  const contact = (on: boolean) =>
    `h-3.5 w-[5px] rounded-[1px] ${on ? 'bg-contact' : 'border border-edge'}`
  return (
    <span role="img" aria-label={words} title={words} className="inline-flex gap-[3px]">
      <span className={contact(song.in_library)} />
      <span className={contact(song.on_ipod)} />
    </span>
  )
}
