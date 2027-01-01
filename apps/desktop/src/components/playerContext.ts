import { createContext, useContext, type RefObject } from 'react'
import type { Song } from '../api/client'

export interface PlayerControls {
  song: Song | null
  playing: boolean
  problem: string | null
  /** The element itself, for what changes many times a second. */
  audio: RefObject<HTMLAudioElement | null>
  /** Plays a song. `from` is the list it was picked from, for going on to the next one. `seconds` starts it partway. */
  play: (song: Song, from?: Song[], seconds?: number) => void
  /** Puts songs right after this one, or after everything else. Plays them if nothing is on. */
  queue: (songs: Song[], where: 'next' | 'last') => void
  toggle: () => void
  seek: (seconds: number) => void
  /** Moves forward or back from where the song is now. */
  nudge: (seconds: number) => void
  /** Null when there is nothing that way. */
  next: (() => void) | null
  previous: (() => void) | null
}

export const PlayerContext = createContext<PlayerControls | null>(null)

export function usePlayer(): PlayerControls {
  const player = useContext(PlayerContext)
  if (!player) throw new Error('No player')
  return player
}
