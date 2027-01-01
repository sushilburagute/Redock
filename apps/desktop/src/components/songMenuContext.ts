import { createContext, useContext } from 'react'
import type { Song } from '../api/client'

export interface MenuFor {
  songs: Song[]
  /** What the songs are together, such as an album's name. Left out for a single song. */
  name?: string
  /** The list a single song is in, for going on to the next one. */
  from?: Song[]
}

/** Opens the menu for some songs at a place on the screen. */
export const SongMenuContext = createContext<(what: MenuFor, at: { clientX: number; clientY: number }) => void>(() => undefined)
export const useSongMenu = () => useContext(SongMenuContext)
