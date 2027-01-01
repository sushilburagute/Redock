import { useMemo, useRef, useState, type ReactNode } from 'react'
import type { Song } from '../api/client'
import { useMedia } from '../api/queries'
import { length } from '../lib/format'
import { Cover } from './Cover'
import { PlayerContext } from './playerContext'

/** Plays master files, to check a song by ear. It isn't a music player. */
export function Player({ children }: { children: ReactNode }) {
  const media = useMedia()
  const audio = useRef<HTMLAudioElement>(null)
  const [song, setSong] = useState<Song | null>(null)
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)
  const [problem, setProblem] = useState<string | null>(null)

  const controls = useMemo(
    () => ({
      song,
      playing,
      play: (next: Song) => {
        const element = audio.current
        if (!element) return
        setSong(next)
        setTime(0)
        const source = media(next.id, 'audio')
        setProblem(source ? null : 'This song is only on the iPod. Redock plays songs from your library.')
        if (source) {
          element.src = source
          element.play().catch(() => setProblem('This song can’t be played. Its drive may be unplugged, or the file is damaged.'))
        } else {
          element.removeAttribute('src')
          element.load()
        }
      },
    }),
    [song, playing, media],
  )
  const total = song ? song.duration_ms / 1000 : 0

  return (
    <PlayerContext.Provider value={controls}>
      {children}
      {/* eslint-disable-next-line jsx-a11y/media-has-caption -- songs have no captions */}
      <audio
        ref={audio}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
      />
      {song && (
        <section aria-label="Now playing" className="mx-3 mt-2 flex items-center gap-4 rounded-lg bg-face px-4 py-2">
          <Cover song={song} size={36} />
          <div className="w-64 min-w-0">
            <p className="truncate font-semibold">{song.title}</p>
            <p className="truncate text-sm text-ink-soft">{song.artist}</p>
          </div>
          {problem ? (
            <p role="alert" className="flex-1 text-hold">{problem}</p>
          ) : (
            <>
              <button
                type="button"
                onClick={() => (playing ? audio.current?.pause() : void audio.current?.play())}
                className="w-16 rounded-md border border-edge py-1 hover:bg-face-alt"
              >
                {playing ? 'Pause' : 'Play'}
              </button>
              <input
                type="range"
                aria-label="Position"
                aria-valuetext={`${length(time * 1000)} of ${length(song.duration_ms)}`}
                min={0}
                max={total}
                step={1}
                value={Math.min(time, total)}
                onChange={(event) => {
                  if (audio.current) audio.current.currentTime = Number(event.target.value)
                }}
                className="h-1 flex-1 accent-lit"
              />
              <span className="w-24 text-right text-sm text-ink-soft">{length(time * 1000)} / {length(song.duration_ms)}</span>
            </>
          )}
          <button
            type="button"
            aria-label="Close the player"
            onClick={() => {
              audio.current?.pause()
              setSong(null)
            }}
            className="rounded-md px-2 py-1 text-ink-soft hover:bg-face-alt hover:text-ink"
          >
            ✕
          </button>
        </section>
      )}
    </PlayerContext.Provider>
  )
}
