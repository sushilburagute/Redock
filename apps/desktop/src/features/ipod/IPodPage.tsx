import { useMemo, useState } from 'react'
import type { Comparison, Song } from '../../api/client'
import { useActions, useComparison, useSongs, useStatus } from '../../api/queries'
import { Button } from '../../components/Button'
import { Empty, Loading, Page } from '../../components/Page'
import { SongTable } from '../../components/SongTable'
import { Tabs } from '../../components/Tabs'
import { ago, gigabytes } from '../../lib/format'

type View = 'different' | 'only_library' | 'only_ipod' | 'everything'
const FIELD_NAMES: Record<string, string> = {
  title: 'Title', artist: 'Artist', album: 'Album', album_artist: 'Album artist', genre: 'Genre',
  year: 'Year', track_number: 'Track number', disc_number: 'Disc number',
}

export function IPodPage() {
  const status = useStatus().data
  const songs = useSongs().data
  const found = useComparison().data
  const { readIPod } = useActions()
  const [view, setView] = useState<View>('only_ipod')
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const pick = (ids: string[]) => ids.flatMap((id) => byId.get(id) ?? [])
  const onlyIPod = useMemo(() => pick(found?.only_on_ipod ?? []), [found, byId]) // eslint-disable-line react-hooks/exhaustive-deps
  const onlyLibrary = useMemo(() => pick(found?.only_in_library ?? []), [found, byId]) // eslint-disable-line react-hooks/exhaustive-deps
  const everything = useMemo(() => songs?.filter((song) => song.on_ipod) ?? [], [songs])

  const ipod = status?.ipod
  if (!status || !found || !songs) return <Page title="iPod"><Loading>Comparing your library and iPod</Loading></Page>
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
      intro={`${ipod.model}${ipod.firmware ? `, version ${ipod.firmware}` : ''}. Read ${ago(ipod.last_read)}. Redock can’t change your iPod yet; this shows what a sync would need to settle.`}
      actions={ipod.connected && ipod.capacity_bytes > 0 && (
        <div className="w-56 shrink-0 pt-2">
          <div className="h-2.5 overflow-hidden rounded-[2px] bg-face-alt ring-1 ring-line">
            <div className="h-full bg-ink-soft" style={{ width: `${(used / ipod.capacity_bytes) * 100}%` }} />
          </div>
          <p className="mt-1 text-right text-sm text-ink-soft">{gigabytes(ipod.free_bytes)} free of {gigabytes(ipod.capacity_bytes)}</p>
        </div>
      )}
    >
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
        ]}
      >
        {view === 'different' ? (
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
                <Value text={field.library} />
                <Value text={field.ipod} />
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  )
}

/** Extra spaces are drawn, since they can be the only difference. */
function Value({ text }: { text: string }) {
  const parts = text.split(/(^\s+|\s+$|\s{2,})/)
  return (
    <td className={`truncate pr-4 ${text ? '' : 'text-hold'}`} title={text}>
      {text
        ? parts.map((part, index) =>
            part && !part.trim() ? (
              <span key={index} role="img" aria-label="extra space" className="text-hold">{'␣'.repeat(part.length)}</span>
            ) : part,
          )
        : 'Empty'}
    </td>
  )
}
