import { useMemo } from 'react'
import { useListening, useSongs, useStatus } from '../../api/queries'
import { BarList, Card, Columns, Stat } from '../../components/charts'
import { Cover } from '../../components/Cover'
import { Empty, Loading, Page } from '../../components/Page'
import { SongLines } from '../../components/SongLines'
import { Button } from '../../components/ui/button'
import { ago, number, songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'
import { forgotten, genres, hours, lastPlayedByMonth, listenedMs, playsByDecade, playsOf, recent, topAlbums, topArtists, topSongs } from '../../lib/stats'

const plays = (value: number) => `${number(value)} ${value === 1 ? 'play' : 'plays'}`

/** What the iPod knows about listening. It counts plays, and remembers only the latest. */
export function AnalyticsPage() {
  const all = useSongs()
  const ipod = useStatus().data?.ipod
  const days = useListening().data ?? []
  const songs = useMemo(() => all.data?.filter((song) => song.on_ipod && song.kind === 'music') ?? [], [all.data])
  const found = useMemo(() => ({
    plays: playsOf(songs),
    listened: listenedMs(songs),
    played: songs.filter((song) => song.plays > 0).length,
    skips: songs.reduce((sum, song) => sum + song.skips, 0),
    songs: topSongs(songs, 8),
    artists: topArtists(songs, 8),
    albums: topAlbums(songs, 6),
    genres: genres(songs, 'plays').slice(0, 8),
    months: lastPlayedByMonth(songs),
    decades: playsByDecade(songs),
    recent: recent(songs, 6),
    forgotten: forgotten(songs, 6),
    skipped: songs.filter((song) => song.skips > 0).sort((a, b) => b.skips - a.skips).slice(0, 6),
  }), [songs])

  if (all.error) return <Page title="Analytics"><Empty wrong title="Your songs couldn’t be loaded">{all.error.message}</Empty></Page>
  if (!all.data) return <Page title="Analytics"><Loading>Adding it all up</Loading></Page>
  if (!found.plays) {
    return (
      <Page title="Analytics">
        <Empty title={songs.length ? 'Nothing has been played yet' : 'Connect your iPod to see what you listen to'} action={<Button variant="secondary" onClick={() => go('ipod')}>Go to your iPod</Button>}>
          Plays are counted by the iPod, and Redock reads them when it’s connected.
        </Empty>
      </Page>
    )
  }
  return (
    <Page title="Analytics" actions={ipod?.last_read && <p className="type-meta text-fg-tertiary">From {ipod.name}, read {ago(ipod.last_read)}</p>}>
      <div className="scroll-area min-h-0 flex-1 space-y-3 p-4">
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
            ) : <p className="max-w-[44ch] type-body text-fg-tertiary italic">This starts filling in from your next listen. The iPod only keeps totals, so Redock notes what’s new each time you connect it.</p>}
          </Card>
        </div>
        <div className="grid gap-3 @min-[46rem]:grid-cols-2">
          <Card title="Genres" note="By plays"><BarList bars={found.genres} /></Card>
          <Card title="Decades" note="Plays by the year a song came out"><Columns bars={found.decades} unit={plays} label="Plays by decade" /></Card>
        </div>
        <div className="grid gap-3 @min-[46rem]:grid-cols-3">
          <Card title="Played lately"><SongLines songs={found.recent} say={(song) => ago(song.last_played)} empty="Nothing yet" /></Card>
          <Card title="Old favorites" note="Loved once, not heard for six months"><SongLines songs={found.forgotten} say={(song) => plays(song.plays)} empty="You’ve kept up with all of them" /></Card>
          <Card title="Skipped most"><SongLines songs={found.skipped} say={(song) => `${number(song.skips)} times`} empty="You haven’t skipped anything" /></Card>
        </div>
      </div>
    </Page>
  )
}
