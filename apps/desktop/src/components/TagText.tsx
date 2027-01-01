import type { TagValue } from '../api/client'

export const FIELD_NAMES: Record<string, string> = {
  title: 'Title', artist: 'Artist', album: 'Album', album_artist: 'Album artist', composer: 'Composer', genre: 'Genre',
  year: 'Year', track_number: 'Track number', disc_number: 'Disc number', compilation: 'Compilation', cover: 'Cover',
}

/** One tag's value. Extra spaces are drawn, since they can be the only difference. */
export function TagText({ text }: { text: TagValue | undefined }) {
  if (typeof text === 'boolean') return <>{text ? 'Yes' : 'No'}</>
  const words = text ? String(text) : ''
  if (!words) return <span className="text-fg-quaternary italic">Empty</span>
  return words.split(/(^\s+|\s+$|\s{2,})/).map((part, index) =>
    part && !part.trim() ? (
      <span key={index} role="img" aria-label="extra space" className="text-warning">{'␣'.repeat(part.length)}</span>
    ) : part,
  )
}
