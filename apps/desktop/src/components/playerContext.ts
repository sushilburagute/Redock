import { createContext, useContext } from 'react'
import type { Song } from '../api/client'

export interface PlayerControls {
  song: Song | null
  playing: boolean
  play: (song: Song) => void
}

export const PlayerContext = createContext<PlayerControls>({ song: null, playing: false, play: () => undefined })
export const usePlayer = () => useContext(PlayerContext)
