import type { Song } from '../api/client'

export type Show = 'all' | 'missing_tags' | 'missing_artwork' | 'only_ipod' | 'only_library' | 'unreadable'

export const SHOW_LABELS: Record<Show, string> = {
  all: 'All songs',
  missing_tags: 'Missing tags',
  missing_artwork: 'Missing artwork',
  only_ipod: 'Only on the iPod',
  only_library: 'Only in your library',
  unreadable: 'Can’t be read',
}

export type SortKey = 'album' | 'title' | 'artist' | 'duration_ms' | 'plays' | 'rating' | 'added' | 'genre'
export interface Sort {
  key: SortKey
  down: boolean
}

export interface Group {
  key: string
  name: string
  detail: string
  songs: Song[]
}

/** Case, accents and curly quotes removed. Hindi vowel signs are kept. */
export function fold(text: string): string {
  return text.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[‘’]/g, "'").normalize('NFC').toLowerCase()
}

const searchText = new WeakMap<Song, string>()
function textOf(song: Song): string {
  let text = searchText.get(song)
  if (text === undefined) {
    text = fold(`${song.title} ${song.artist} ${song.album} ${song.album_artist}`)
    searchText.set(song, text)
  }
  return text
}

export function filterSongs(songs: Song[], query: string, show: Show): Song[] {
  const words = fold(query).split(/\s+/).filter(Boolean)
  return songs.filter((song) => isShown(song, show) && words.every((word) => textOf(song).includes(word)))
}

function isShown(song: Song, show: Show): boolean {
  switch (show) {
    case 'all':
      return true
    case 'missing_tags':
      return song.missing.some((field) => field !== 'artwork')
    case 'missing_artwork':
      return song.missing.includes('artwork')
    case 'only_ipod':
      return !song.in_library
    case 'only_library':
      return !song.on_ipod
    case 'unreadable':
      return song.problem !== null
  }
}

const collator = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true })
/** Empty names go last, where they're easy to find and out of the way. */
const byName = (a: string, b: string) => (a === '' ? 1 : 0) - (b === '' ? 1 : 0) || collator.compare(a, b)

export const albumArtist = (song: Song) => song.album_artist || song.artist

function groupBy(songs: Song[], keyOf: (song: Song) => string, describe: (songs: Song[]) => [string, string]) {
  const groups = new Map<string, Song[]>()
  for (const song of songs) {
    const key = keyOf(song)
    const group = groups.get(key)
    if (group) group.push(song)
    else groups.set(key, [song])
  }
  return [...groups].map(([key, members]): Group => {
    const [name, detail] = describe(members)
    return { key, name, detail, songs: members }
  })
}

export const artistKey = (song: Song) => fold(albumArtist(song))
export const albumKey = (song: Song) => `${artistKey(song)}\n${fold(song.album)}`

export function shuffled<T>(items: T[]): T[] {
  const mixed = [...items]
  for (let last = mixed.length - 1; last > 0; last--) {
    const other = Math.floor(Math.random() * (last + 1))
    ;[mixed[last], mixed[other]] = [mixed[other] as T, mixed[last] as T]
  }
  return mixed
}

/** When a group last got a song. */
export const addedOf = (songs: Song[]) => Math.max(0, ...songs.map((song) => song.added))

export function groupArtists(songs: Song[]): Group[] {
  return groupBy(songs, artistKey, (s) => [albumArtist(first(s)), count(s.length)]).sort((a, b) =>
    byName(a.name, b.name),
  )
}

export function groupAlbums(songs: Song[]): Group[] {
  return groupBy(
    songs,
    albumKey,
    (s) => [first(s).album, albumArtist(first(s))],
  ).sort((a, b) => byName(a.name, b.name) || byName(a.detail, b.detail))
}

const first = (songs: Song[]) => songs[0] as Song
const count = (n: number) => n.toLocaleString()

export function sortSongs(songs: Song[], { key, down }: Sort): Song[] {
  const inAlbum = (a: Song, b: Song) =>
    byName(albumArtist(a), albumArtist(b)) ||
    byName(a.album, b.album) ||
    a.disc_number - b.disc_number ||
    a.track_number - b.track_number ||
    byName(a.title, b.title)
  const compare = (a: Song, b: Song) => {
    if (key === 'album') return inAlbum(a, b)
    const x = a[key]
    const y = b[key]
    return typeof x === 'string' ? byName(x, y as string) : x - (y as number)
  }
  const sorted = [...songs].sort((a, b) => compare(a, b) || inAlbum(a, b))
  return down ? sorted.reverse() : sorted
}
