import { ArrowClockwise, DeviceMobile } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import type { Comparison, Song } from '../../api/client'
import { lost, useActions, useBatchActions, useComparison, useSongs, useStatus } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Meter } from '../../components/Meter'
import { Empty, Failed, Loading, Page } from '../../components/Page'
import { Table, TableHead } from '../../components/Table'
import { SongTable } from '../../components/SongTable'
import { Tabs } from '../../components/Tabs'
import { FIELD_NAMES, TagText } from '../../components/TagText'
import { Alert } from '../../components/Alert'
import { Overview } from './Overview'
import { Backups } from './Backups'
import { Interrupted } from '../recovery/Interrupted'
import { songs as songCount } from '../../lib/format'
import { review } from '../../lib/review'
import { system } from '../../lib/system'

export type View = 'overview' | 'different' | 'only_library' | 'only_ipod' | 'everything' | 'backups'
export function IPodPage() {
  const status = useStatus().data
  const allSongs = useSongs()
  const comparison = useComparison()
  const songs = allSongs.data
  const found = comparison.data
  const { readIPod } = useActions()
  const { sync, copy, seenLostSongs } = useBatchActions()
  const [view, setView] = useState<View>('overview')
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const pick = (ids: string[]) => ids.flatMap((id) => byId.get(id) ?? [])
  const onlyIPod = useMemo(() => pick(found?.only_on_ipod ?? []), [found, byId]) // eslint-disable-line react-hooks/exhaustive-deps
  const onlyLibrary = useMemo(() => pick(found?.only_in_library ?? []), [found, byId]) // eslint-disable-line react-hooks/exhaustive-deps
  const everything = useMemo(() => songs?.filter((song) => song.on_ipod) ?? [], [songs])

  const copyable = onlyIPod.filter((song) => song.kind === 'music')

  const ipod = status?.ipod
  const missing = lost(comparison, allSongs)
  if (missing.length) return <Page title={ipod?.name || 'iPod'}><Failed title="Your library and iPod couldn’t be compared" of={missing} /></Page>
  if (!status || !found || !songs) return <Page title={ipod?.name || 'iPod'}><Loading>Comparing your library and iPod</Loading></Page>
  if (ipod?.interrupted) return <Page title={ipod.name}><Interrupted /></Page>
  if (!ipod?.last_read) {
    return (
      <Page title="iPod">
        {ipod?.reading ? <Empty icon={DeviceMobile} title="Reading your iPod" action={<Meter waiting />}>Keep it connected. Redock only reads it, and then compares it with your library.</Empty> : (
          <Empty
            {...(ipod?.problem ? { tone: 'wrong' } : { icon: DeviceMobile })}
            title={ipod?.problem ? 'Your iPod couldn’t be read' : 'Connect your iPod'}
            action={<Button onClick={() => readIPod.mutate()}><ArrowClockwise size={14} />{ipod?.problem ? 'Try again' : 'Look for iPod'}</Button>}
          >
            {ipod?.problem ?? `Plug it in with its cable and wait for it to appear in ${system.files}. Redock only reads it. If ${system.mac ? 'Music' : 'iTunes'} opens, close it.`}
          </Empty>
        )}
      </Page>
    )
  }

  return (
    <Page
      title={ipod.name}
      actions={ipod.connected && (
        <div className="flex shrink-0 items-center gap-2">
          <Button variant={view === 'backups' ? 'secondary' : 'primary'} disabled={sync.isPending} onClick={() => sync.mutate(undefined, { onSuccess: (batch) => review(batch.id) })}>Review a sync</Button>
        </div>
      )}
    >
      {(sync.error ?? copy.error) && <Warning tone="error">{(sync.error ?? copy.error)?.message}</Warning>}
      {ipod.lost_songs > 0 && (
        <Warning>
          Another program removed {songCount(ipod.lost_songs)} from this iPod since Redock last read it. That’s usually {system.mac ? 'Finder' : 'iTunes'} syncing. Turn off its syncing first, then use “Review a sync” to put back the ones in your library.{' '}
          <button type="button" onClick={() => seenLostSongs.mutate()} className="text-fg underline decoration-line-strong underline-offset-2 hover:decoration-fg">Dismiss</button>
        </Warning>
      )}
      {status.itunes_opens_by_itself && (
        <Warning>
          iTunes is set to open when this iPod is connected, and could sync over what Redock does. In Task Manager, open Startup apps, disable iTunesHelper and restart your PC.
        </Warning>
      )}
      {!ipod.supported && <Warning>Redock is made for the iPod Classic 6th gen. It will never write to this model.</Warning>}
      {status.conflicting_apps.length > 0 && (
        <Warning>{status.conflicting_apps.join(' and ')} {status.conflicting_apps.length > 1 ? 'are' : 'is'} running and could change the iPod while you look. Close {status.conflicting_apps.length > 1 ? 'them' : 'it'} to be sure this stays accurate.</Warning>
      )}
      <Tabs<View>
        label="What to compare"
        value={view}
        onChange={setView}
        tabs={[
          { id: 'overview', label: 'Overview' },
          { id: 'only_ipod', label: 'Only on the iPod', count: found.only_on_ipod.length },
          { id: 'only_library', label: 'Only in your library', count: found.only_in_library.length },
          { id: 'different', label: 'Different tags', count: found.different.length },
          { id: 'everything', label: 'Everything on the iPod', count: everything.length },
          { id: 'backups', label: 'Backups' },
        ]}
      >
        {view === 'only_ipod' && copyable.length > 0 && (
          <div className="flex items-center gap-4 border-b border-line-subtle px-4 py-2">
            <p className="type-body">Copy these to your library, so you have them in both places. Videos stay where they are for now.</p>
            <Button variant="secondary" className="ml-auto shrink-0" disabled={copy.isPending} onClick={() => copy.mutate(
              { title: `Copy ${songCount(copyable.length)} from the iPod`, songIds: copyable.map((song) => song.id) },
              { onSuccess: (batch) => review(batch.id) },
            )}>
              Copy {songCount(copyable.length)} to library
            </Button>
          </div>
        )}
        {view === 'overview' ? <Overview ipod={ipod} songs={everything} found={found} onView={setView} /> : view === 'backups' ? <Backups /> : view === 'different' ? (
          <Differences items={found.different} songs={byId} />
        ) : (
          <SongsOr
            empty={!everything.length}
            songs={view === 'only_ipod' ? onlyIPod : view === 'only_library' ? onlyLibrary : everything}
            title={view === 'only_ipod' ? 'Everything on the iPod is in your library' : view === 'only_library' ? 'Your whole library is on the iPod' : 'This iPod is empty'}
          />
        )}
      </Tabs>
    </Page>
  )
}

function Warning({ tone = 'warning', children }: { tone?: 'warning' | 'error'; children: React.ReactNode }) {
  return <Alert tone={tone} className="mx-4 mt-3">{children}</Alert>
}

function SongsOr({ songs, title, empty }: { songs: Song[]; title: string; /** Nothing there at all, rather than nothing left to do. */ empty: boolean }) {
  return songs.length ? <SongTable songs={songs} label="Songs" /> : <Empty small {...(empty ? { icon: DeviceMobile } : { tone: 'good' })} title={title} />
}

function Differences({ items, songs }: { items: Comparison['different']; songs: Map<string, Song> }) {
  if (!items.length) return <Empty small tone="good" title="Tags are the same on both" />
  return (
    <div className="scroll-area min-h-0 flex-1">
      <Table>
        <TableHead>
          <tr>
            <th className="w-[32%]">Song</th>
            <th className="w-[16%]">Tag</th>
            <th>In your library</th>
            <th>On the iPod</th>
          </tr>
        </TableHead>
        <tbody>
          {items.flatMap((item) =>
            item.fields.map((field, index) => (
              <tr key={`${item.song_id}-${field.field}`} className={index === 0 ? 'border-t border-line' : ''}>
                <td className="truncate type-ui text-fg">{index === 0 && (songs.get(item.song_id)?.title || 'No title')}</td>
                <td className="text-fg-tertiary">{FIELD_NAMES[field.field] ?? field.field}</td>
                <td className="truncate" title={field.library}><TagText text={field.library} /></td>
                <td className="truncate" title={field.ipod}><TagText text={field.ipod} /></td>
              </tr>
            )),
          )}
        </tbody>
      </Table>
    </div>
  )
}
