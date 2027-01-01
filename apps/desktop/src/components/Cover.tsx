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
      <span aria-hidden style={box} className="grid shrink-0 place-items-center rounded-[3px] border border-line bg-face-alt">
        <span className="size-2/5 rounded-full border border-line" />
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
      className="shrink-0 rounded-[3px] bg-face-alt object-cover"
    />
  )
}
