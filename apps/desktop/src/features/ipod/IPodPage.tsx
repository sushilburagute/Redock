import { useMemo, useState } from 'react'
import type { Comparison, Song } from '../../api/client'
import { useActions, useBatchActions, useComparison, useSongs, useStatus } from '../../api/queries'
import { Button } from '../../components/Button'
import { Empty, Loading, Page } from '../../components/Page'
import { SongTable } from '../../components/SongTable'
import { Tabs } from '../../components/Tabs'
import { FIELD_NAMES, TagText } from '../../components/TagText'
import { Backups } from './Backups'
import { Interrupted } from './Interrupted'
import { ago, gigabytes, songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'

type View = 'different' | 'only_library' | 'only_ipod' | 'everything' | 'backups'
export function IPodPage() {
  const status = useStatus().data
  const songs = useSongs().data
  const found = useComparison().data
  const { readIPod } = useActions()
  const { sync, copy, seenLostSongs } = useBatchActions()
  const [view, setView] = useState<View>('only_ipod')
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const pick = (ids: string[]) => ids.flatMap((id) => byId.get(id) ?? [])
  const onlyIPod = useMemo(() => pick(found?.only_on_ipod ?? []), [found, byId]) // eslint-disable-line react-hooks/exhaustive-deps
  const onlyLibrary = useMemo(() => pick(found?.only_in_library ?? []), [found, byId]) // eslint-disable-line react-hooks/exhaustive-deps
  const everything = useMemo(() => songs?.filter((song) => song.on_ipod) ?? [], [songs])

  const copyable = onlyIPod.filter((song) => song.kind === 'music')

  const ipod = status?.ipod
  if (!status || !found || !songs) return <Page title="iPod"><Loading>Comparing your library and iPod</Loading></Page>
  if (ipod?.interrupted) return <Page title={ipod.name}><Interrupted /></Page>
  if (!ipod?.last_read) {
    return (
      <Page title="iPod">
        <Empty
          title={ipod?.problem ? 'Your iPod couldn’t be read' : ipod?.reading ? 'Reading your iPod' : 'Connect your iPod'}
          action={!ipod?.reading && <Button onClick={() => readIPod.mutate()}>Look for iPod</Button>}
        >
          {ipod?.problem ?? 'Plug it in with its cable and wait for it to appear in File Explorer. Redock only reads it. If iTunes opens, close it.'}
        </Empty>
      </Page>
    )
  }

  const used = ipod.capacity_bytes - ipod.free_bytes
  return (
    <Page
      title={ipod.name}
      intro={`${ipod.model}${ipod.firmware ? `, version ${ipod.firmware}` : ''}. Read ${ago(ipod.last_read)}. Nothing changes until you approve it.`}
      actions={ipod.connected && ipod.capacity_bytes > 0 && (
        <div className="flex shrink-0 items-start gap-6">
        <Button disabled={sync.isPending} onClick={() => sync.mutate(undefined, { onSuccess: (batch) => go('changes', batch.id) })}>Review a sync</Button>
        <div className="w-56 pt-2">
          <div className="h-2.5 overflow-hidden rounded-[2px] bg-face-alt ring-1 ring-line">
            <div className="h-full bg-ink-soft" style={{ width: `${(used / ipod.capacity_bytes) * 100}%` }} />
          </div>
          <p className="mt-1 text-right text-sm text-ink-soft">{gigabytes(ipod.free_bytes)} free of {gigabytes(ipod.capacity_bytes)}</p>
        </div>
        </div>
      )}
    >
      {(sync.error ?? copy.error) && <Warning>{(sync.error ?? copy.error)?.message}</Warning>}
      {ipod.lost_songs > 0 && (
        <Warning>
          Another program removed {songCount(ipod.lost_songs)} from this iPod since Redock last read it. That’s usually iTunes syncing. Turn off its syncing first, then use “Review a sync” to put back the ones in your library.{' '}
          <button type="button" onClick={() => seenLostSongs.mutate()} className="text-lit hover:underline">Dismiss</button>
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
          { id: 'only_ipod', label: 'Only on the iPod', count: found.only_on_ipod.length },
          { id: 'only_library', label: 'Only in your library', count: found.only_in_library.length },
          { id: 'different', label: 'Different tags', count: found.different.length },
          { id: 'everything', label: 'Everything on the iPod', count: everything.length },
          { id: 'backups', label: 'Backups' },
        ]}
      >
        {view === 'only_ipod' && copyable.length > 0 && (
          <div className="flex items-center gap-4 border-b border-line px-5 py-2.5">
            <p className="text-ink-soft">Copy these to your library, so you have them in both places. Videos stay where they are for now.</p>
            <Button quiet className="ml-auto shrink-0" disabled={copy.isPending} onClick={() => copy.mutate(
              { title: `Copy ${songCount(copyable.length)} from the iPod`, songIds: copyable.map((song) => song.id) },
              { onSuccess: (batch) => go('changes', batch.id) },
            )}>
              Copy {songCount(copyable.length)} to library
            </Button>
          </div>
        )}
        {view === 'backups' ? <Backups /> : view === 'different' ? (
          <Differences items={found.different} songs={byId} />
        ) : (
          <SongsOr
            songs={view === 'only_ipod' ? onlyIPod : view === 'only_library' ? onlyLibrary : everything}
            title={view === 'only_ipod' ? 'Everything on the iPod is in your library' : view === 'only_library' ? 'Your whole library is on the iPod' : 'This iPod is empty'}
          />
        )}
      </Tabs>
    </Page>
  )
}

function Warning({ children }: { children: React.ReactNode }) {
  return <p role="alert" className="mx-6 mb-4 max-w-[80ch] border-l-4 border-hold pl-3">{children}</p>
}

function SongsOr({ songs, title }: { songs: Song[]; title: string }) {
  return songs.length ? <SongTable songs={songs} label="Songs" /> : <Empty title={title} />
}

function Differences({ items, songs }: { items: Comparison['different']; songs: Map<string, Song> }) {
  if (!items.length) return <Empty title="Tags are the same on both" />
  return (
    <div className="scroll-area min-h-0 flex-1 px-6 pb-4">
      <table className="narrow w-full table-fixed text-left">
        <thead className="sticky top-0 bg-face text-sm text-ink-soft">
          <tr>
            <th className="w-[32%] py-2 font-normal">Song</th>
            <th className="w-[16%] font-normal">Tag</th>
            <th className="font-normal">In your library</th>
            <th className="font-normal">On the iPod</th>
          </tr>
        </thead>
        <tbody>
          {items.flatMap((item) =>
            item.fields.map((field, index) => (
              <tr key={`${item.song_id}-${field.field}`} className={index === 0 ? 'border-t border-line' : ''}>
                <td className="truncate py-1.5 pr-4">{index === 0 && (songs.get(item.song_id)?.title || 'No title')}</td>
                <td className="pr-4 text-ink-soft">{FIELD_NAMES[field.field] ?? field.field}</td>
                <td className="truncate pr-4" title={field.library}><TagText text={field.library} /></td>
                <td className="truncate pr-4" title={field.ipod}><TagText text={field.ipod} /></td>
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  )
}
