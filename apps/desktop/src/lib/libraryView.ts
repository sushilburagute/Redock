import { useSyncExternalStore } from 'react'
import type { Song } from '../api/client'
import { go } from './route'
import { albumKey, artistKey } from './songs'

export const VIEWS = ['browse', 'songs', 'albums', 'artists', 'new'] as const
export type View = (typeof VIEWS)[number]

interface Place {
  view: View
  /** The artist and album being looked at, by their keys. */
  artist: string | null
  album: string | null
}

const KEY = 'library-view'
const listeners = new Set<() => void>()
let place: Place = { view: VIEWS.find((view) => view === localStorage.getItem(KEY)) ?? 'browse', artist: null, album: null }

/** Where the Library is. Kept while other pages are open, so coming back changes nothing. */
export function setPlace(next: Partial<Place>) {
  place = { ...place, ...next }
  if (next.view) localStorage.setItem(KEY, next.view)
  listeners.forEach((listener) => listener())
}

export function showAlbum(song: Song) {
  setPlace({ view: 'albums', artist: null, album: albumKey(song) })
  go('library')
}

export function showArtist(song: Song) {
  setPlace({ view: 'artists', artist: artistKey(song), album: null })
  go('library')
}

export function usePlace(): Place {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, () => place)
}
