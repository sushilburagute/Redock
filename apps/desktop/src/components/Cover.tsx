import { VinylRecord } from '@phosphor-icons/react'
import { useState } from 'react'
import type { Song } from '../api/client'
import { useMedia } from '../api/queries'

/** An album cover, or a blank sleeve when there isn't one. Decorative: the name is beside it. */
export function Cover({ song, size }: { song: Song | undefined; size: number }) {
  const media = useMedia()
  const source = song?.has_artwork ? media(song.id, size > 96 ? 'cover/large' : 'cover/small') : undefined
  const [failed, setFailed] = useState<string>()
  const box = { width: size, height: size }
  if (!source || failed === source) {
    return (
      <span aria-hidden style={box} className="grid shrink-0 place-items-center rounded-[4px] border border-line-subtle bg-surface-2 text-fg-quaternary">
        <VinylRecord weight="light" size={Math.round(size * 0.45)} />
      </span>
    )
  }
  return (
    <img
      src={source}
      alt=""
      loading="lazy"
      decoding="async"
      draggable={false}
      style={box}
      onError={() => setFailed(source)}
      className="shrink-0 rounded-[4px] bg-surface-2 object-cover"
    />
  )
}
