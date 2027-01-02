import type { Song } from '../api/client'
import { fold, groupAlbums } from './songs'

const DAY = 86_400
const NO_GENRE = 'No genre'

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

export const genres = (songs: Song[], by: 'plays' | 'songs') => tally(songs, (song) => song.genre || NO_GENRE, (song) => (by === 'plays' ? song.plays : 1))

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

/** The genres that matter most, by songs and plays alike. One list for a page, so a genre keeps its colour. */
export function mainGenres(songs: Song[], count: number): Count[] {
  const [total, heard] = [Math.max(1, songs.length), Math.max(1, playsOf(songs))]
  return tally(songs, (song) => song.genre || NO_GENRE, (song) => 1 / total + song.plays / heard).slice(0, count)
}

/** Songs by the decade they came out, split into the given genres and, last, the rest. */
export function genresByDecade(songs: Song[], keys: string[]): { key: string; name: string; values: number[] }[] {
  const place = new Map(keys.map((key, index) => [key, index]))
  const decades = new Map<number, number[]>()
  for (const song of songs) {
    if (song.year < 1900) continue
    const decade = Math.floor(song.year / 10) * 10
    const values = decades.get(decade) ?? Array.from({ length: keys.length + 1 }, () => 0)
    const at = place.get(fold((song.genre || NO_GENRE).trim())) ?? keys.length
    values[at] = (values[at] ?? 0) + 1
    decades.set(decade, values)
  }
  if (!decades.size) return []
  const [first, last] = [Math.min(...decades.keys()), Math.max(...decades.keys())]
  return Array.from({ length: (last - first) / 10 + 1 }, (_, index) => {
    const decade = first + index * 10
    return { key: String(decade), name: `${decade}s`, values: decades.get(decade) ?? Array.from({ length: keys.length + 1 }, () => 0) }
  })
}

/** How many songs the library had, day by day at first and month by month once it's older. */
export function growth(songs: Song[], now = new Date()): (Count & { shown: string })[] {
  const added = songs.map((song) => song.added).filter((time) => time > 0).sort((a, b) => a - b)
  if (!added[0]) return []
  const first = new Date(added[0] * 1000)
  const daily = now.getTime() / 1000 - added[0] < 62 * DAY
  const ends: Date[] = []
  if (daily) {
    // From the day before, so the first songs show as a rise.
    for (let end = new Date(first.getFullYear(), first.getMonth(), first.getDate()); ends.at(-1) === undefined || (ends.at(-1) as Date) <= now; end = new Date(end.getFullYear(), end.getMonth(), end.getDate() + 1)) ends.push(end)
  } else {
    const months = Math.min(36, (now.getFullYear() - first.getFullYear()) * 12 + now.getMonth() - first.getMonth() + 1)
    for (let back = months; back >= 0; back--) ends.push(new Date(now.getFullYear(), now.getMonth() + 1 - back, 1))
  }
  let at = 0
  return ends.map((end) => {
    while (at < added.length && (added[at] ?? 0) * 1000 < end.getTime()) at++
    const last = new Date(end.getTime() - 1)
    return {
      key: String(end.getTime()),
      name: `at the end of ${last.toLocaleDateString(undefined, daily ? { day: 'numeric', month: 'long' } : { month: 'long', year: 'numeric' })}`,
      shown: last.toLocaleDateString(undefined, daily ? { day: 'numeric', month: 'short' } : { month: 'short', year: '2-digit' }),
      value: at,
    }
  })
}

const MINUTES = [0, 2, 3, 4, 5, 6]

/** Songs by how long they last, in whole minutes. */
export function lengths(songs: Song[]): (Count & { shown: string })[] {
  return MINUTES.map((from, index) => {
    const to = MINUTES[index + 1] ?? Infinity
    const shown = to === Infinity ? `${from}+` : `${from}–${to}`
    const name = from === 0 ? `under ${to} minutes` : to === Infinity ? `${from} minutes or more` : `${from} to ${to} minutes`
    return { key: shown, name, shown, value: songs.filter((song) => song.duration_ms >= from * 60_000 && song.duration_ms < to * 60_000).length }
  })
}

const QUALITIES: [name: string, from: number][] = [['320 kbps and up', 310], ['256 kbps', 250], ['192 kbps', 185], ['160 kbps', 155], ['128 kbps or less', 0]]

export const qualities = (songs: Song[]): Count[] =>
  QUALITIES.map(([name, from], index) => ({
    key: name,
    name,
    value: songs.filter((song) => song.bitrate_kbps >= from && song.bitrate_kbps < (QUALITIES[index - 1]?.[1] ?? Infinity)).length,
  }))

export const biggestArtists = (songs: Song[], count: number) => tally(songs, artistOf, () => 1).filter((artist) => artist.name).slice(0, count)
