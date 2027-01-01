import type { Song } from '../api/client'
import { fold, groupAlbums } from './songs'

const DAY = 86_400

export const playsOf = (songs: Song[]) => songs.reduce((sum, song) => sum + song.plays, 0)
/** An estimate: the iPod counts a play when a song ends, not how long it was heard. */
export const listenedMs = (songs: Song[]) => songs.reduce((sum, song) => sum + song.plays * song.duration_ms, 0)

export function hours(ms: number): string {
  const total = ms / 3_600_000
  if (total >= 1) return `${Math.round(total).toLocaleString()} ${Math.round(total) === 1 ? 'hour' : 'hours'}`
  return `${Math.round(ms / 60_000)} min`
}

export interface Count {
  key: string
  name: string
  value: number
}

function tally(songs: Song[], keyOf: (song: Song) => string, amount: (song: Song) => number): Count[] {
  const found = new Map<string, Count>()
  for (const song of songs) {
    const name = keyOf(song).trim()
    const key = fold(name)
    const entry = found.get(key)
    if (entry) entry.value += amount(song)
    else found.set(key, { key, name, value: amount(song) })
  }
  return [...found.values()].filter((entry) => entry.value > 0).sort((a, b) => b.value - a.value)
}

export const genres = (songs: Song[], by: 'plays' | 'songs') => tally(songs, (song) => song.genre || 'No genre', (song) => (by === 'plays' ? song.plays : 1))

export const topSongs = (songs: Song[], count: number) => songs.filter((song) => song.plays > 0).sort((a, b) => b.plays - a.plays || b.last_played - a.last_played).slice(0, count)

/** One name for a song. On a collection, that's whoever is credited first. */
function artistOf(song: Song): string {
  const shared = song.compilation || fold(song.album_artist) === 'various artists'
  return shared ? (song.artist.split(/[;,]/)[0] ?? '') : song.album_artist || song.artist
}

export const topArtists = (songs: Song[], count: number) => tally(songs, artistOf, (song) => song.plays).filter((artist) => artist.name).slice(0, count)

export const topAlbums = (songs: Song[], count: number) =>
  groupAlbums(songs).map((group) => ({ ...group, plays: playsOf(group.songs) })).filter((group) => group.name && group.plays > 0).sort((a, b) => b.plays - a.plays).slice(0, count)

export const recent = (songs: Song[], count: number) => songs.filter((song) => song.last_played > 0).sort((a, b) => b.last_played - a.last_played).slice(0, count)

/** Played a lot once, and not for half a year. */
export function forgotten(songs: Song[], count: number, now = Date.now()): Song[] {
  const before = now / 1000 - 182 * DAY
  return songs.filter((song) => song.plays >= 5 && song.last_played > 0 && song.last_played < before).sort((a, b) => b.plays - a.plays).slice(0, count)
}

/** How many songs were last played in each of the last twelve months. */
export function lastPlayedByMonth(songs: Song[], now = new Date()): (Count & { shown: string })[] {
  const months = Array.from({ length: 12 }, (_, index) => {
    const date = new Date(now.getFullYear(), now.getMonth() - 11 + index, 1)
    return {
      key: `${date.getFullYear()}-${date.getMonth()}`,
      name: `in ${date.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}`,
      shown: date.toLocaleDateString(undefined, { month: 'short' }),
      value: 0,
    }
  })
  const byKey = new Map(months.map((month) => [month.key, month]))
  for (const song of songs) {
    if (!song.last_played) continue
    const date = new Date(song.last_played * 1000)
    const month = byKey.get(`${date.getFullYear()}-${date.getMonth()}`)
    if (month) month.value += 1
  }
  return months
}

/** Plays by the decade a song came out, with no gaps between the first and the last. */
export function playsByDecade(songs: Song[]): (Count & { shown: string })[] {
  const plays = new Map<number, number>()
  for (const song of songs) {
    if (song.year < 1900 || !song.plays) continue
    const decade = Math.floor(song.year / 10) * 10
    plays.set(decade, (plays.get(decade) ?? 0) + song.plays)
  }
  if (!plays.size) return []
  const [first, last] = [Math.min(...plays.keys()), Math.max(...plays.keys())]
  return Array.from({ length: (last - first) / 10 + 1 }, (_, index) => {
    const decade = first + index * 10
    return { key: String(decade), name: `from the ${decade}s`, shown: `${decade}s`, value: plays.get(decade) ?? 0 }
  })
}
