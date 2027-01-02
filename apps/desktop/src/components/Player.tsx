import { Pause, Play, SkipBack, SkipForward, SpeakerSimpleHigh, SpeakerSimpleLow, SpeakerSimpleX, WarningCircle } from '@phosphor-icons/react'
import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import type { Song } from '../api/client'
import { useMedia, useWaveform } from '../api/queries'
import { listenTo, setVolume, toggleMuted, useVolume } from '../lib/sound'
import { cn } from '../lib/cn'
import { length } from '../lib/format'
import { Cover } from './Cover'
import { useCoverColor } from './coverColor'
import { EqualizerButton } from './EqualizerButton'
import { PlayerContext, usePlayer, type PlayerControls } from './playerContext'
import { Button } from './ui/button'
import { Visualizer } from './Visualizer'
import { useHeard, Wave } from './Waveform'

const ONLY_ON_IPOD = 'This song is only on the iPod. Redock plays songs from your library.'
const CANT_PLAY = 'This song can’t be played. Its drive may be unplugged, or the file is damaged.'
/** Where the space bar already means something else. */
const USES_SPACE = 'input, textarea, button, a, select, [role=listbox], [role=dialog], [role=menu], [role=tab]'

/**
 * Plays files from the library, one after another from the list they were picked from.
 * These plays are for checking and sampling, so Analytics never counts them.
 */
export function PlayerProvider({ children }: { children: ReactNode }) {
  const media = useMedia()
  const audio = useRef<HTMLAudioElement>(null)
  const [queue, setQueue] = useState<{ songs: Song[]; at: number } | null>(null)
  const [playing, setPlaying] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const song = queue?.songs[queue.at] ?? null

  /** Where to begin, once the song has loaded enough to be moved in. */
  const begin = useRef(0)

  const start = useCallback((songs: Song[], at: number, seconds = 0) => {
    const element = audio.current
    const next = songs[at]
    if (!element || !next) return
    setQueue({ songs, at })
    const source = media(next.id, 'audio')
    setProblem(source ? null : ONLY_ON_IPOD)
    if (source) {
      listenTo(element)
      begin.current = seconds
      element.src = source
      // Moving on before a song has loaded ends the first request. That isn't a problem.
      element.play().catch((error: unknown) => {
        if (!(error instanceof DOMException && error.name === 'AbortError')) setProblem(CANT_PLAY)
      })
    } else {
      element.removeAttribute('src')
      element.load()
      setPlaying(false)
    }
  }, [media])

  const controls = useMemo((): PlayerControls => {
    const step = (by: 1 | -1) => {
      if (!queue) return null
      let at = queue.at + by
      // Songs that are only on the iPod are stepped over.
      while (queue.songs[at] && !queue.songs[at]?.in_library) at += by
      return queue.songs[at] ? () => start(queue.songs, at) : null
    }
    return {
      song,
      playing,
      problem,
      audio,
      play: (next, from = [next], seconds) => {
        if (seconds !== undefined && next.id === song?.id && audio.current?.src && !problem) {
          audio.current.currentTime = seconds
          void audio.current.play().catch(() => setProblem(CANT_PLAY))
          return
        }
        const at = from.findIndex((one) => one.id === next.id)
        if (at < 0) start([next], 0, seconds)
        else start(from, at, seconds)
      },
      queue: (songs, where) => {
        if (!queue) return start(songs, 0)
        const after = where === 'next' ? queue.at + 1 : queue.songs.length
        setQueue({ at: queue.at, songs: [...queue.songs.slice(0, after), ...songs, ...queue.songs.slice(after)] })
      },
      toggle: () => {
        if (!audio.current?.src) return
        listenTo(audio.current)
        if (audio.current.paused) void audio.current.play().catch(() => setProblem(CANT_PLAY))
        else audio.current.pause()
      },
      seek: (seconds) => { if (audio.current) audio.current.currentTime = seconds },
      nudge: (seconds) => {
        const element = audio.current
        if (element) element.currentTime = Math.max(0, Math.min(element.duration || 0, element.currentTime + seconds))
      },
      next: step(1),
      previous: step(-1),
    }
  }, [queue, song, playing, problem, start])

  // The keyboard's media keys, and the space bar where nothing else uses it.
  useEffect(() => {
    const session = navigator.mediaSession
    session.metadata = song ? new MediaMetadata({ title: song.title, artist: song.artist, album: song.album }) : null
    session.setActionHandler('nexttrack', controls.next)
    session.setActionHandler('previoustrack', controls.previous)
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== ' ' || event.ctrlKey || event.altKey || (event.target as Element).closest(USES_SPACE)) return
      event.preventDefault()
      controls.toggle()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [controls, song])

  return (
    <PlayerContext.Provider value={controls}>
      {children}
      {/* eslint-disable-next-line jsx-a11y/media-has-caption -- songs have no captions */}
      <audio
        ref={audio}
        // So the waveform may look at the sound, which comes from the service's own address.
        crossOrigin="anonymous"
        onLoadedMetadata={(event) => { if (begin.current) event.currentTarget.currentTime = begin.current; begin.current = 0 }}
        onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => controls.next?.()} />
    </PlayerContext.Provider>
  )
}

/** The player in the title bar. Always there, so nothing moves when a song starts. */
export function PlayerBar() {
  const { song, playing, problem, toggle, next, previous } = usePlayer()
  const color = useCoverColor(song)
  const control = 'size-7 disabled:opacity-35'
  return (
    <section aria-label="Now playing" className="flex min-w-0 flex-1 items-center gap-1">
      <Button variant="ghost" size="icon" aria-label="Previous song" disabled={!previous} onClick={() => previous?.()} className={control}><SkipBack weight="fill" /></Button>
      <Button variant="ghost" size="icon" aria-label={playing ? 'Pause' : 'Play'} disabled={!song || Boolean(problem)} onClick={toggle} className={`${control} text-fg`}>
        {playing ? <Pause weight="fill" size={18} /> : <Play weight="fill" size={18} />}
      </Button>
      <Button variant="ghost" size="icon" aria-label="Next song" disabled={!next} onClick={() => next?.()} className={control}><SkipForward weight="fill" /></Button>
      <div style={color} className={cn('mx-1 flex h-9 min-w-0 flex-1 items-center gap-2 rounded-md border border-line-subtle pr-2 pl-1 type-meta transition-colors duration-300', color ? 'cover-wash' : 'bg-surface-1')}>
        {!song ? <p className="w-full truncate text-center text-fg-quaternary italic">Pick a song to play</p> : (
          <>
            <Cover song={song} size={26} />
            <p className={`min-w-0 truncate ${problem ? 'max-w-[35%]' : 'w-[34%] shrink-0'}`} title={`${song.title}, ${song.artist}`}>
              <span className="font-ui text-fg">{song.title}</span> <span className="text-fg-tertiary">{song.artist}</span>
            </p>
            {problem ? (
              <p role="alert" className="flex min-w-0 flex-1 items-center gap-1.5 text-danger" title={problem}><WarningCircle weight="fill" size={14} className="shrink-0" /><span className="truncate">{problem}</span></p>
            ) : (
              <>
                <Seek key={song.id} song={song} />
                <Visualizer bars={10} width={36} height={18} className="shrink-0 text-cover max-[960px]:hidden" />
              </>
            )}
          </>
        )}
      </div>
      <EqualizerButton />
      <Volume />
    </section>
  )
}

const STEP = 5

/** Moves through the song. It looks like the song's waveform, and is a slider underneath. */
function Seek({ song }: { song: Song }) {
  const { seek, nudge } = usePlayer()
  const levels = useWaveform(song)
  const heard = useHeard(song)
  const total = song.duration_ms / 1000
  const now = heard * total
  return (
    <div className="flex min-w-0 flex-1 items-center gap-1.5 text-fg-tertiary">
      <span className="w-8 shrink-0 text-right">{length(now * 1000)}</span>
      <span className="relative h-6 min-w-0 flex-1">
        <span className="absolute inset-x-0 top-1/2 h-4 -translate-y-1/2">
          {levels ? <Wave levels={levels} bars={90} heard={heard} /> : (
            <span className="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 overflow-hidden rounded-full bg-surface-4"><span className="block h-full bg-cover" style={{ width: `${heard * 100}%` }} /></span>
          )}
        </span>
        <input
          type="range"
          aria-label="Position"
          aria-valuetext={`${length(now * 1000)} of ${length(song.duration_ms)}`}
          min={0}
          max={total}
          step={0.1}
          value={now}
          onChange={(event) => seek(Number(event.target.value))}
          onKeyDown={(event) => {
            const by = { ArrowRight: STEP, ArrowUp: STEP, ArrowLeft: -STEP, ArrowDown: -STEP }[event.key]
            if (!by) return
            event.preventDefault()
            nudge(by)
          }}
          className="over absolute inset-0 size-full"
        />
      </span>
      <span className="w-8 shrink-0">{length(song.duration_ms)}</span>
    </div>
  )
}

function Volume() {
  const { volume, muted } = useVolume()
  const shown = muted ? 0 : volume
  const Icon = shown === 0 ? SpeakerSimpleX : shown < 0.5 ? SpeakerSimpleLow : SpeakerSimpleHigh
  return (
    <div className="flex shrink-0 items-center" onWheel={(event) => setVolume(shown - Math.sign(event.deltaY) * 0.05)}>
      <Button variant="ghost" size="icon" aria-label={muted ? 'Turn the sound on' : 'Mute'} aria-pressed={muted} onClick={toggleMuted} className="size-8"><Icon weight="fill" /></Button>
      <input
        type="range"
        aria-label="Volume"
        aria-valuetext={`${Math.round(shown * 100)}%`}
        min={0}
        max={1}
        step={0.05}
        value={shown}
        onChange={(event) => setVolume(Number(event.target.value))}
        style={{ '--at': `${shown * 100}%` } as CSSProperties}
        className="w-20 max-[960px]:w-14"
      />
    </div>
  )
}
