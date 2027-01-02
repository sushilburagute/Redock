import { ArrowLeft, ClockClockwise } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import type { Song } from '../../api/client'
import { ColumnList } from '../../components/ColumnList'
import { Cover } from '../../components/Cover'
import { Empty } from '../../components/Page'
import { SongTable } from '../../components/SongTable'
import { Button } from '../../components/ui/button'
import { Select } from '../../components/ui/select'
import { ago, number, songs as songCount } from '../../lib/format'
import { setPlace, showArtist, usePlace } from '../../lib/libraryView'
import { addedOf, groupAlbums, groupArtists, type Group } from '../../lib/songs'
import { hours, playsOf } from '../../lib/stats'
import { AlbumGrid, type Section } from './AlbumGrid'
import { Header } from './Header'

interface Props {
  songs: Song[]
  onSelect: (songs: Song[]) => void
}

const yearOf = (album: Group) => Math.max(0, ...album.songs.map((song) => song.year))
const lengthOf = (songs: Song[]) => hours(songs.reduce((sum, song) => sum + song.duration_ms, 0))

/** The columns Redock has always had: artists, their albums, and the songs. */
export function Browse({ songs, onSelect }: Props) {
  const place = usePlace()
  const artists = useMemo(() => groupArtists(songs), [songs])
  // A choice that the search has hidden counts as no choice, and comes back with it.
  const artist = artists.find((group) => group.key === place.artist)
  const byArtist = artist?.songs ?? songs
  const albums = useMemo(() => groupAlbums(byArtist), [byArtist])
  const album = albums.find((group) => group.key === place.album)
  return (
    <div className="grid min-h-0 flex-1 grid-cols-[13rem_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] @min-[54rem]:grid-cols-[10rem_13rem_minmax(0,1fr)] @min-[70rem]:grid-cols-[12rem_14rem_minmax(0,1fr)]">
      <div className="hidden @min-[54rem]:contents">
        <ColumnList label="Artists" all="All artists" groups={artists} value={artist?.key ?? null} onChange={(key) => setPlace({ artist: key, album: null })} />
      </div>
      <ColumnList label="Albums" all="All albums" groups={albums} value={album?.key ?? null} onChange={(key) => setPlace({ album: key })} covers />
      <div className="flex min-h-0 flex-col">
        {album && <Header name={album.name || 'No album'} songs={album.songs} size={96}>{[album.detail, yearOf(album), songCount(album.songs.length)].filter(Boolean).join(', ')}</Header>}
        <SongTable songs={album?.songs ?? byArtist} label={album ? `Songs on ${album.name}` : 'Songs'} look={album ? 'album' : 'list'} onSelect={onSelect} />
      </div>
    </div>
  )
}

export function Songs({ songs, onSelect }: Props) {
  return <SongTable songs={songs} label="Songs" look="roomy" start="title" onSelect={onSelect} />
}

const ORDERS = [['name', 'By name'], ['artist', 'By artist'], ['year', 'Newest releases'], ['plays', 'Most played']] as const
type Order = (typeof ORDERS)[number][0]

export function Albums({ songs, onSelect }: Props) {
  const place = usePlace()
  const [order, setOrder] = useState<Order>('name')
  const albums = useMemo(() => {
    if (order === 'artist') return groupArtists(songs).flatMap((artist) => groupAlbums(artist.songs))
    const found = groupAlbums(songs)
    if (order === 'year') return found.sort((a, b) => yearOf(b) - yearOf(a))
    if (order === 'plays') return found.map((album) => ({ album, plays: playsOf(album.songs) })).sort((a, b) => b.plays - a.plays).map(({ album }) => album)
    return found
  }, [songs, order])
  const sections = useMemo((): Section[] => [{ albums }], [albums])
  const album = place.album === null ? undefined : albums.find((group) => group.key === place.album)
  if (album) return <Album album={album} onSelect={onSelect} />
  return (
    <>
      <div className="flex shrink-0 items-center justify-between px-4 pt-3">
        <p className="type-meta text-fg-tertiary">{number(albums.length)} {albums.length === 1 ? 'album' : 'albums'}</p>
        <Select label="Order of albums" value={order} options={ORDERS} onChange={setOrder} />
      </div>
      <AlbumGrid
        sections={sections}
        label="Albums"
        say={(one) => [one.detail || 'No artist', order === 'plays' ? `${number(playsOf(one.songs))} plays` : yearOf(one)].filter(Boolean).join(', ')}
        onOpen={(one) => setPlace({ album: one.key })}
      />
    </>
  )
}

function Album({ album, onSelect }: { album: Group; onSelect: Props['onSelect'] }) {
  const first = album.songs[0]
  const genre = album.songs.find((song) => song.genre)?.genre
  return (
    <>
      <div className="px-2.5 pt-2"><Button variant="ghost" size="sm" onClick={() => setPlace({ album: null })}><ArrowLeft size={14} />All albums</Button></div>
      <Header name={album.name || 'No album'} songs={album.songs} size={148}>
        {first && <button type="button" onClick={() => showArtist(first)} className="rounded-[3px] text-fg-secondary underline-offset-2 hover:underline">{album.detail || 'No artist'}</button>}
        {', '}{[yearOf(album), genre, songCount(album.songs.length), lengthOf(album.songs)].filter(Boolean).join(', ')}
      </Header>
      <SongTable songs={album.songs} label={`Songs on ${album.name}`} look="album" onSelect={onSelect} />
    </>
  )
}

export function Artists({ songs, onSelect }: Props) {
  const place = usePlace()
  const artists = useMemo(() => groupArtists(songs), [songs])
  const artist = artists.find((group) => group.key === place.artist) ?? artists[0]
  const albums = useMemo(() => (artist ? groupAlbums(artist.songs).sort((a, b) => yearOf(b) - yearOf(a)) : []), [artist])
  if (!artist) return null
  const album = albums.find((group) => group.key === place.album)
  return (
    <div className="grid min-h-0 flex-1 grid-cols-[14rem_minmax(0,1fr)] grid-rows-[minmax(0,1fr)]">
      <ColumnList label="Artists" groups={artists} value={artist.key} onChange={(key) => setPlace({ artist: key, album: null })} faces />
      <section aria-label={artist.name || 'No artist'} className="flex min-h-0 flex-col">
        <Header name={artist.name || 'No artist'} songs={artist.songs} size={96}>
          {[`${number(albums.length)} ${albums.length === 1 ? 'album' : 'albums'}`, songCount(artist.songs.length), lengthOf(artist.songs), `${number(playsOf(artist.songs))} plays`].join(', ')}
        </Header>
        <ul aria-label="Albums" className="flex shrink-0 gap-3 overflow-x-auto px-4 pb-3">
          {albums.map((one) => (
            <li key={one.key} className="w-24 shrink-0">
              {/* Pressing the album again shows all of the artist's songs. */}
              <button type="button" aria-pressed={one.key === album?.key} title={one.name} onClick={() => setPlace({ album: one.key === album?.key ? null : one.key })} className="group block w-full rounded-[4px] text-left">
                <span className={one.key === album?.key ? 'block rounded-[4px] outline-2 outline-offset-1 outline-brand' : 'block'}><Cover song={one.songs.find((song) => song.has_artwork && song.in_library)} size={96} /></span>
                <span className="mt-1.5 block truncate type-meta text-fg-secondary group-hover:text-fg">{one.name || 'No album'}</span>
                <span className="block type-meta text-fg-tertiary">{yearOf(one) || 'No year'}</span>
              </button>
            </li>
          ))}
        </ul>
        <SongTable key={artist.key} songs={album?.songs ?? artist.songs} label={album ? `Songs on ${album.name}` : `Songs by ${artist.name}`} look={album ? 'album' : 'list'} onSelect={onSelect} />
      </section>
    </div>
  )
}

const DAY = 86_400
const AGES: [title: string, days: number][] = [['This week', 7], ['This month', 31], ['Last three months', 92], ['This past year', 365], ['Earlier', Infinity]]

/** What came in lately, newest first. */
export function NewlyAdded({ songs, onSelect }: Props) {
  const [as, setAs] = useState<'albums' | 'songs'>('albums')
  const [now] = useState(() => Date.now() / 1000)
  const mine = useMemo(() => songs.filter((song) => song.added > 0), [songs])
  const sections = useMemo((): Section[] => {
    const albums = groupAlbums(mine).map((album) => ({ album, added: addedOf(album.songs) })).sort((a, b) => b.added - a.added)
    return AGES.map(([title, days], index) => ({
      title,
      albums: albums.filter(({ added }) => (now - added) / DAY < days && (now - added) / DAY >= (AGES[index - 1]?.[1] ?? -Infinity)).map(({ album }) => album),
    }))
  }, [mine, now])
  if (!mine.length) return <Empty small icon={ClockClockwise} title="Nothing here yet">Songs in your music folder appear here by when you got them.</Empty>
  return (
    <>
      <div role="group" aria-label="Show as" className="flex shrink-0 gap-0.5 px-2.5 pt-2.5">
        {(['albums', 'songs'] as const).map((one) => <Button key={one} variant="ghost" size="sm" aria-pressed={as === one} onClick={() => setAs(one)} className={as === one ? 'bg-surface-3 text-fg' : ''}>{one === 'albums' ? 'Albums' : 'Songs'}</Button>)}
      </div>
      {as === 'songs' ? <SongTable songs={mine} label="Newly added songs" look="roomy" start="added" onSelect={onSelect} /> : (
        <AlbumGrid sections={sections} label="Newly added albums" say={(album) => `${album.detail || 'No artist'}, ${ago(addedOf(album.songs))}`} onOpen={(album) => setPlace({ view: 'albums', album: album.key })} />
      )}
    </>
  )
}
