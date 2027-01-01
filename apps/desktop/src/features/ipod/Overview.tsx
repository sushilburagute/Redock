import { CheckCircle, FastForward, Pause, Play, Rewind, Warning, WarningCircle, type Icon } from '@phosphor-icons/react'
import { useMemo, type ReactNode } from 'react'
import type { Comparison, Song, Status } from '../../api/client'
import { useBackups, usePlaylists } from '../../api/queries'
import { BarList, Card, Parts, Stat, type Part } from '../../components/charts'
import { Cover } from '../../components/Cover'
import { Dot } from '../../components/Dot'
import { SongLines } from '../../components/SongLines'
import { cn } from '../../lib/cn'
import { ago, gigabytes, number, songs as songCount } from '../../lib/format'
import { groupAlbums, groupArtists } from '../../lib/songs'
import { genres, hours, recent } from '../../lib/stats'
import type { View } from './IPodPage'

const DAY = 86_400
const QUALITIES: [name: string, from: number][] = [['320 kbps and up', 310], ['256 kbps', 250], ['192 kbps', 185], ['160 kbps', 155], ['128 kbps or less', 0]]

/** The iPod at a glance: what's on it, how full it is, and what could do with attention. */
export function Overview({ ipod, songs, found, onView }: { ipod: NonNullable<Status['ipod']>; songs: Song[]; found: Comparison; onView: (view: View) => void }) {
  const playlists = usePlaylists().data?.filter((playlist) => playlist.on_ipod).length
  const backups = useBackups().data
  const music = useMemo(() => songs.filter((song) => song.kind === 'music'), [songs])
  const facts = useMemo(() => {
    const size = (list: Song[]) => list.reduce((sum, song) => sum + song.size, 0)
    return {
      music: size(music),
      video: size(songs.filter((song) => song.kind !== 'music')),
      videos: songs.length - music.length,
      length: music.reduce((sum, song) => sum + song.duration_ms, 0),
      artists: groupArtists(music).length,
      albums: groupAlbums(music).length,
      genres: genres(music, 'songs').slice(0, 6),
      recent: recent(music, 5),
      qualities: QUALITIES.map(([name, from], index) => ({
        key: name,
        name,
        value: music.filter((song) => song.bitrate_kbps >= from && song.bitrate_kbps < (QUALITIES[index - 1]?.[1] ?? Infinity)).length,
      })),
    }
  }, [songs, music])

  const used = ipod.capacity_bytes - ipod.free_bytes
  const other = Math.max(0, used - facts.music - facts.video)
  const space: Part[] = [
    { key: 'music', name: 'Music', value: facts.music, shown: gigabytes(facts.music), color: 'bg-chart-1' },
    { key: 'video', name: 'Video', value: facts.video, shown: gigabytes(facts.video), color: 'bg-chart-3' },
    ...(ipod.capacity_bytes ? [
      { key: 'other', name: 'Covers and other files', value: other, shown: gigabytes(other), color: 'bg-fg-quaternary' },
      { key: 'free', name: 'Free', value: ipod.free_bytes, shown: gigabytes(ipod.free_bytes), color: 'bg-surface-4' },
    ] : []),
  ]
  const match: Part[] = [
    { key: 'both', name: 'On both', value: found.matched, shown: number(found.matched), color: 'bg-chart-2' },
    { key: 'ipod', name: 'Only on the iPod', value: found.only_on_ipod.length, shown: number(found.only_on_ipod.length), color: 'bg-chart-1', onClick: () => onView('only_ipod') },
    { key: 'library', name: 'Only in your library', value: found.only_in_library.length, shown: number(found.only_in_library.length), color: 'bg-chart-3', onClick: () => onView('only_library') },
  ]
  const latest = backups?.backups.filter((backup) => backup.complete && backup.this_ipod).map((backup) => backup.created).sort((a, b) => b - a)[0]
  const oldBackup = !latest || latest < (ipod.last_read ?? 0) - 60 * DAY
  const full = ipod.capacity_bytes > 0 && ipod.free_bytes / ipod.capacity_bytes < 0.05

  return (
    <div className="scroll-area min-h-0 flex-1 space-y-3 p-4">
      <section aria-label="Your iPod" className="flex items-center gap-8 rounded-lg border border-line bg-surface-2 p-5">
        <Picture song={facts.recent[0]} name={ipod.name} />
        <div className="min-w-0 flex-1">
          <p className={cn('flex w-fit items-center gap-1.5 rounded-full border px-2 py-0.5 type-meta font-ui', ipod.connected ? 'border-success/30 bg-success/10 text-success' : 'border-line bg-fill text-fg-tertiary')}>
            <Dot state={ipod.connected ? 'good' : 'off'} />{ipod.connected ? 'Connected' : 'Not connected'}
          </p>
          <h2 className="mt-2.5 truncate text-[22px] leading-7 font-strong tracking-[-0.022em] text-fg">{ipod.name}</h2>
          <p className="type-body text-fg-tertiary">{[ipod.model, ipod.firmware && `version ${ipod.firmware}`, ipod.last_read && `read ${ago(ipod.last_read)}`].filter(Boolean).join(', ')}</p>
          <div className="mt-5">
            <p className="mb-2 flex justify-between type-ui text-fg">
              {ipod.capacity_bytes ? <>{gigabytes(used)} used<span className="font-normal text-fg-tertiary">{gigabytes(ipod.capacity_bytes)} in all</span></> : 'Space used when last read'}
            </p>
            <Parts label="Space on the iPod" parts={space} />
          </div>
        </div>
      </section>

      <div className="grid grid-cols-3 gap-3 @min-[52rem]:grid-cols-6">
        <Stat label="Songs" value={number(music.length)} />
        <Stat label="Artists" value={number(facts.artists)} />
        <Stat label="Albums" value={number(facts.albums)} />
        <Stat label="Playlists" value={playlists === undefined ? '–' : number(playlists)} />
        <Stat label="Videos" value={number(facts.videos)} />
        <Stat label="Music" value={hours(facts.length)} />
      </div>

      <div className="grid gap-3 @min-[52rem]:grid-cols-2">
        <Card title="In step with your library" note={`${Math.round((found.matched / Math.max(1, found.matched + found.only_in_library.length + found.only_on_ipod.length)) * 100)}% of songs are in both places`}>
          <Parts label="Where songs are" parts={match} />
        </Card>
        <Card title="Worth a look">
          <ul className="-my-1">
            <Check good={!ipod.lost_songs} bad>{ipod.lost_songs ? `${songCount(ipod.lost_songs)} removed by another program` : 'No other program has removed songs'}</Check>
            <Check good={!found.different.length} onClick={found.different.length ? () => onView('different') : undefined}>{found.different.length ? `${songCount(found.different.length)} with different tags than your library` : 'Tags match your library'}</Check>
            <Check good={!oldBackup} onClick={() => onView('backups')}>{latest ? `Last backed up ${ago(latest)}` : 'Not backed up yet'}</Check>
            {ipod.capacity_bytes > 0 && <Check good={!full}>{full ? `Nearly full, ${gigabytes(ipod.free_bytes)} left` : `Plenty of room, ${gigabytes(ipod.free_bytes)} left`}</Check>}
          </ul>
        </Card>
      </div>

      <div className="grid gap-3 @min-[52rem]:grid-cols-3">
        <Card title="Played lately"><SongLines songs={facts.recent} say={(song) => ago(song.last_played)} empty="Nothing has been played yet" /></Card>
        <Card title="Genres" note="By songs"><BarList bars={facts.genres} /></Card>
        <Card title="Sound quality" note="By songs"><BarList bars={facts.qualities} /></Card>
      </div>
    </div>
  )
}

function Check({ good, bad = false, onClick, children }: { good: boolean; /** Serious when it isn't good. */ bad?: boolean; onClick?: () => void; children: ReactNode }) {
  const Icon: Icon = good ? CheckCircle : bad ? WarningCircle : Warning
  return (
    <li className="flex items-center gap-2 border-t border-line-subtle py-1.5 first:border-0">
      <Icon weight="fill" className={cn('shrink-0', good ? 'text-success' : bad ? 'text-danger' : 'text-warning')} />
      <span className="min-w-0 flex-1 truncate type-ui">{children}</span>
      {onClick && <button type="button" onClick={onClick} className="rounded-[3px] type-ui text-fg-tertiary underline decoration-line-strong underline-offset-2 hover:text-fg">Open</button>}
    </li>
  )
}

/** An iPod Classic, showing the song it played last. */
function Picture({ song, name }: { song: Song | undefined; name: string }) {
  return (
    <div aria-hidden className="flex h-[228px] w-[138px] shrink-0 flex-col items-center rounded-[14px] border border-line-strong bg-[#d4d7da] p-2.5 shadow-[inset_0_0_0_1px_rgba(255,255,255,0.35)] @max-[40rem]:hidden">
      <div className="flex h-[92px] w-full flex-col overflow-hidden rounded-[5px] border border-black/60 bg-[#f6f7f8] text-[#111214]">
        <p className="truncate border-b border-black/10 bg-black/5 px-1.5 text-[8px] leading-3 font-strong">{song ? 'Last played' : name}</p>
        <div className="flex min-h-0 flex-1 items-center gap-1.5 px-1.5">
          <Cover song={song} size={44} />
          <div className="min-w-0">
            <p className="line-clamp-2 text-[8px] leading-[10px] font-strong">{song?.title || name}</p>
            <p className="mt-0.5 line-clamp-2 text-[7px] leading-[9px] opacity-65">{song?.artist}</p>
          </div>
        </div>
      </div>
      <div className="relative mt-auto mb-1 grid size-[104px] place-items-center rounded-full bg-[#f6f7f8] text-[#8a8f98]">
        <span className="absolute top-2 text-[8px] leading-none font-strong tracking-[0.06em]">MENU</span>
        <Rewind weight="fill" size={10} className="absolute left-2" />
        <FastForward weight="fill" size={10} className="absolute right-2" />
        <span className="absolute bottom-2 flex"><Play weight="fill" size={8} /><Pause weight="fill" size={8} /></span>
        <span className="size-[38px] rounded-full bg-[#d4d7da]" />
      </div>
    </div>
  )
}
