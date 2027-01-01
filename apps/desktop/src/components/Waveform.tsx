import { memo, useEffect, useMemo, useRef, useState, type MouseEvent } from 'react'
import type { Song } from '../api/client'
import { useWaveform } from '../api/queries'
import { length } from '../lib/format'
import { usePlayer } from './playerContext'

/** One shape of bars, mirrored around the middle, in a box 100 wide and 20 high. */
function shape(levels: number[] | null | undefined, bars: number): string {
  const wide = 100 / bars
  return Array.from({ length: bars }, (_, bar) => {
    const part = levels?.slice(Math.floor((bar / bars) * levels.length), Math.ceil(((bar + 1) / bars) * levels.length))
    const level = part?.length ? part.reduce((sum, one) => sum + one, 0) / part.length / 255 : 0
    const tall = Math.max(1, level * 20)
    return `M${(bar * wide + wide * 0.18).toFixed(2)} ${((20 - tall) / 2).toFixed(2)}h${(wide * 0.64).toFixed(2)}v${tall.toFixed(2)}h-${(wide * 0.64).toFixed(2)}z`
  }).join('')
}

/** The shape alone, with the part that has been heard filled in. */
export const Wave = memo(function Wave({ levels, bars, heard }: { levels: number[] | null | undefined; bars: number; heard: number }) {
  const path = useMemo(() => shape(levels, bars), [levels, bars])
  return (
    <span aria-hidden className="relative block size-full">
      <svg viewBox="0 0 100 20" preserveAspectRatio="none" className="absolute inset-0 size-full fill-fg-quaternary/60"><path d={path} /></svg>
      {heard > 0 && (
        <svg viewBox="0 0 100 20" preserveAspectRatio="none" className="absolute inset-0 size-full fill-brand-hover" style={{ clipPath: `inset(0 ${100 - heard * 100}% 0 0)` }}><path d={path} /></svg>
      )}
    </span>
  )
})

/** How far the song that's playing has come, from 0 to 1. Draws only where it's used. */
export function useHeard(song: Song): number {
  const { audio, song: current } = usePlayer()
  const here = current?.id === song.id
  const [heard, setHeard] = useState(0)
  useEffect(() => {
    const element = audio.current
    if (!here || !element) return
    const update = () => setHeard(song.duration_ms ? Math.min(1, (element.currentTime * 1000) / song.duration_ms) : 0)
    update()
    element.addEventListener('timeupdate', update)
    element.addEventListener('seeking', update)
    return () => {
      element.removeEventListener('timeupdate', update)
      element.removeEventListener('seeking', update)
    }
  }, [audio, here, song])
  return here ? heard : 0
}

/** A song's waveform in a list. Pressing it plays the song from there, as a quick preview. */
export function RowWave({ song, from, className }: { song: Song; from: Song[]; className?: string }) {
  const { play } = usePlayer()
  const levels = useWaveform(song)
  const heard = useHeard(song)
  const [at, setAt] = useState<number | null>(null)
  const box = useRef<HTMLSpanElement>(null)
  const place = (event: MouseEvent) => {
    const { left, width } = box.current?.getBoundingClientRect() ?? { left: 0, width: 1 }
    return Math.max(0, Math.min(1, (event.clientX - left) / width))
  }
  if (!song.in_library || song.problem) return <span className={className} />
  return (
    // The list itself plays songs from the keyboard, and the player's slider moves through them.
    // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
    <span
      ref={box}
      data-wave
      title={at === null ? undefined : `Play from ${length(at * song.duration_ms)}`}
      onPointerMove={(event) => setAt(place(event))}
      onPointerLeave={() => setAt(null)}
      onClick={(event) => {
        event.stopPropagation()
        play(song, from, (place(event) * song.duration_ms) / 1000)
      }}
      className={`relative h-full items-center ${className ?? ''}`}
    >
      <span className="block h-5 w-full"><Wave levels={levels} bars={32} heard={heard} /></span>
      {at !== null && <span aria-hidden className="pointer-events-none absolute inset-y-1 w-px bg-fg" style={{ left: `${at * 100}%` }} />}
    </span>
  )
}
