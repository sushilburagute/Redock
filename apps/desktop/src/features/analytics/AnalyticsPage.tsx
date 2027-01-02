import { ChartBar } from '@phosphor-icons/react'
import { useMemo, type ReactNode } from 'react'
import type { Song } from '../../api/client'
import { lost, useListening, useSongs, useStatus } from '../../api/queries'
import { Area, BarList, Breakdown, Card, Columns, MOST_KINDS, Stacked, Stat } from '../../components/charts'
import { Cover } from '../../components/Cover'
import { Empty, Failed, Loading, Nothing, Page } from '../../components/Page'
import { SongLines } from '../../components/SongLines'
import { Button } from '../../components/ui/button'
import { ago, gigabytes, number, songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'
import { groupAlbums, groupArtists } from '../../lib/songs'
import { biggestArtists, forgotten, genres, genresByDecade, growth, hours, lastPlayedByMonth, lengths, listenedMs, mainGenres, playsByDecade, playsOf, qualities, recent, topAlbums, topArtists, topSongs, type Count } from '../../lib/stats'

const plays = (value: number) => `${number(value)} ${value === 1 ? 'play' : 'plays'}`

/** What you listen to, once the iPod has counted some plays, and what your music is made of. */
export function AnalyticsPage() {
  const all = useSongs()
  const ipod = useStatus().data?.ipod
  const music = useMemo(() => all.data?.filter((song) => song.kind === 'music') ?? [], [all.data])
  const onIPod = useMemo(() => music.filter((song) => song.on_ipod), [music])
  const main = useMemo(() => mainGenres(music, MOST_KINDS), [music])
  const listened = useMemo(() => onIPod.some((song) => song.plays > 0), [onIPod])

  if (lost(all).length) return <Page title="Analytics"><Failed title="Your songs couldn’t be loaded" of={[all]} /></Page>
  if (!all.data) return <Page title="Analytics"><Loading>Adding it all up</Loading></Page>
  if (!music.length) {
    return (
      <Page title="Analytics">
        <Empty icon={ChartBar} title="No songs to add up yet" action={<Button variant="secondary" onClick={() => go('add')}>Add music</Button>}>
          Charts of your genres, artists and years appear here once Redock has found some songs.
        </Empty>
      </Page>
    )
  }
  return (
    <Page title="Analytics" actions={ipod?.last_read && <p className="type-meta text-fg-tertiary">From {ipod.name}, read {ago(ipod.last_read)}</p>}>
      <div className="scroll-area min-h-0 flex-1 space-y-3 p-4">
        {listened && <Part title="What you play"><Listening songs={onIPod} main={main} /></Part>}
        <Part title="What you have"><Collection songs={music} main={main} /></Part>
        {!listened && (
          <Card title="What you play">
            <p className="max-w-[66ch] type-body text-fg-tertiary">
              {onIPod.length
                ? 'Your iPod hasn’t counted any plays yet. It adds one when a song plays to the end. Listen for a while, then connect it again, and your top songs, artists and albums appear here.'
                : 'The iPod counts your plays. Connect it, and your top songs, artists and albums appear here.'}
            </p>
            {!onIPod.length && <Button variant="secondary" className="mt-3" onClick={() => go('ipod')}>Go to your iPod</Button>}
          </Card>
        )}
      </div>
    </Page>
  )
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-3 pb-3">
      <h2 className="type-eyebrow text-fg-tertiary">{title}</h2>
      {children}
    </section>
  )
}

function Listening({ songs, main }: { songs: Song[]; main: Count[] }) {
  const listening = useListening()
  const days = listening.data ?? []
  const found = useMemo(() => ({
    plays: playsOf(songs),
    listened: listenedMs(songs),
    played: songs.filter((song) => song.plays > 0).length,
    skips: songs.reduce((sum, song) => sum + song.skips, 0),
    songs: topSongs(songs, 8),
    artists: topArtists(songs, 8),
    albums: topAlbums(songs, 6),
    genres: genres(songs, 'plays'),
    months: lastPlayedByMonth(songs),
    decades: playsByDecade(songs),
    recent: recent(songs, 6),
    forgotten: forgotten(songs, 6),
    skipped: songs.filter((song) => song.skips > 0).sort((a, b) => b.skips - a.skips).slice(0, 6),
  }), [songs])
  return (
    <>
      <div className="grid grid-cols-2 gap-3 @min-[46rem]:grid-cols-4">
        <Stat label="Plays" value={number(found.plays)} note={`${number(found.skips)} skipped`} />
        <Stat label="Listening time" value={hours(found.listened)} note="Estimated from plays and lengths" />
        <Stat label="Songs you’ve played" value={`${Math.round((found.played / songs.length) * 100)}%`} note={`${number(found.played)} of ${songCount(songs.length)}`} />
        <Stat label="Never played" value={number(songs.length - found.played)} note="Still waiting for a first listen" />
      </div>
      <div className="grid gap-3 @min-[46rem]:grid-cols-2">
        <Card title="Top songs"><SongLines songs={found.songs} say={(song) => plays(song.plays)} empty="No songs yet" /></Card>
        <Card title="Top artists"><BarList bars={found.artists.map((artist) => ({ ...artist, shown: plays(artist.value) }))} /></Card>
      </div>
      <Card title="Top albums">
        <ul className="grid grid-cols-3 gap-4 @min-[46rem]:grid-cols-6">
          {found.albums.map((album) => (
            <li key={album.key} className="min-w-0">
              <div className="[&>*]:aspect-square [&>*]:!h-auto [&>*]:!w-full"><Cover song={album.songs.find((song) => song.has_artwork && song.in_library)} size={120} /></div>
              <p className="mt-2 truncate type-ui text-fg" title={album.name}>{album.name}</p>
              <p className="truncate type-meta text-fg-tertiary">{album.detail}</p>
              <p className="type-meta text-fg-tertiary">{plays(album.plays)}</p>
            </li>
          ))}
        </ul>
      </Card>
      <div className="grid gap-3 @min-[46rem]:grid-cols-2">
        <Card title="When you last heard your songs" note="Songs by the month they were last played">
          <Columns bars={found.months} unit={songCount} label="Songs by the month they were last played" />
        </Card>
        <Card title="New plays" note="Found each time Redock reads the iPod">
          {days.length ? (
            <Columns
              label="New plays by the day the iPod was read"
              unit={plays}
              bars={days.slice(-30).map(({ day, plays: value }) => {
                const date = new Date(`${day}T12:00`)
                return { key: day, value, name: `by ${date.toLocaleDateString(undefined, { dateStyle: 'medium' })}`, shown: date.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) }
              })}
            />
          ) : lost(listening).length ? <Failed small title="New plays couldn’t be loaded" of={[listening]} /> : <Nothing icon={ChartBar}>This starts filling in from your next listen. The iPod only keeps totals, so Redock notes what’s new each time you connect it.</Nothing>}
        </Card>
      </div>
      <div className="grid gap-3 @min-[46rem]:grid-cols-2">
        <Breakdown id="genres-played" title="Genres you play" note="By plays" bars={found.genres} main={main.map((kind) => kind.key)} unit={plays} />
        <Card title="Decades you play" note="Plays by the year a song came out"><Columns bars={found.decades} unit={plays} label="Plays by decade" /></Card>
      </div>
      <div className="grid gap-3 @min-[46rem]:grid-cols-3">
        <Card title="Played lately"><SongLines songs={found.recent} say={(song) => ago(song.last_played)} empty="Nothing yet" /></Card>
        <Card title="Old favorites" note="Loved once, not heard for six months"><SongLines songs={found.forgotten} say={(song) => plays(song.plays)} empty="You’ve kept up with all of them" /></Card>
        <Card title="Skipped most"><SongLines songs={found.skipped} say={(song) => `${number(song.skips)} times`} empty="You haven’t skipped anything" /></Card>
      </div>
    </>
  )
}

function Collection({ songs, main }: { songs: Song[]; main: Count[] }) {
  const found = useMemo(() => {
    return {
      kinds: genres(songs, 'songs'),
      decades: genresByDecade(songs, main.map((kind) => kind.key)),
      albums: groupAlbums(songs).filter((album) => album.name).length,
      artists: groupArtists(songs).filter((artist) => artist.name).length,
      biggest: biggestArtists(songs, 8),
      growth: growth(songs),
      lengths: lengths(songs),
      qualities: qualities(songs),
      time: songs.reduce((sum, song) => sum + song.duration_ms, 0),
      size: songs.reduce((sum, song) => sum + song.size, 0),
    }
  }, [songs, main])
  return (
    <>
      <div className="grid grid-cols-2 gap-3 @min-[46rem]:grid-cols-4">
        <Stat label="Songs" value={number(songs.length)} note={gigabytes(found.size)} />
        <Stat label="Artists" value={number(found.artists)} />
        <Stat label="Albums" value={number(found.albums)} />
        <Stat label="Music" value={hours(found.time)} note={`${hours(found.time / Math.max(1, songs.length))} a song on average`} />
      </div>
      <div className="grid gap-3 @min-[46rem]:grid-cols-2">
        <Breakdown id="genres" title="Genres" note="By songs" bars={found.kinds} main={main.map((kind) => kind.key)} unit={songCount} />
        <Card title="Genres through the decades" note="Songs by the year they came out"><Stacked columns={found.decades} kinds={main.map((kind) => kind.name)} unit={songCount} label="Songs by decade and genre" /></Card>
      </div>
      <div className="grid gap-3 @min-[46rem]:grid-cols-2">
        <Card title="Artists with the most songs"><BarList bars={found.biggest.map((artist) => ({ ...artist, shown: songCount(artist.value) }))} /></Card>
        <Card title="How your library grew" note="Songs in your library over time">
          {found.growth.length ? <Area bars={found.growth} unit={songCount} label="Songs in the library over time" /> : <Nothing>Nothing to show yet</Nothing>}
        </Card>
      </div>
      <div className="grid gap-3 @min-[46rem]:grid-cols-2">
        <Breakdown id="quality" title="Sound quality" note="By songs" bars={found.qualities} unit={songCount} />
        <Card title="Song lengths" note="In minutes"><Columns bars={found.lengths} unit={songCount} label="Songs by how long they last" /></Card>
      </div>
    </>
  )
}
