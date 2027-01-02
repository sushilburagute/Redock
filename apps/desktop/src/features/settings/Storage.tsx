import type { StoragePlace } from '../../api/client'
import { lost, useClearCache, useStorage } from '../../api/queries'
import { Alert } from '../../components/Alert'
import { Parts, type Part } from '../../components/charts'
import { Failed, Loading } from '../../components/Page'
import { Button } from '../../components/ui/button'
import { gigabytes, number } from '../../lib/format'
import { system } from '../../lib/system'

type Kind = StoragePlace['kind']
type Group = 'cache' | 'database' | 'undo' | 'rest'

const PLACES: Record<Kind, { name: string; note: string; group: Group }> = {
  database: { name: 'Database', note: 'Your song list, playlists, settings and history of changes. Your music isn’t in it.', group: 'database' },
  covers: { name: 'Small covers', note: 'Made from your songs, so lists load quickly.', group: 'cache' },
  waveforms: { name: 'Waveforms', note: 'How loud each song is along its length.', group: 'cache' },
  lookups: { name: 'Online lookups', note: 'Answers from the online services, so Redock doesn’t ask twice.', group: 'cache' },
  undo: { name: 'Originals for undo', note: 'Your songs from before a change. Redock clears the oldest by itself.', group: 'undo' },
  proposed_covers: { name: 'New covers', note: 'Covers that were chosen for a change.', group: 'rest' },
  converting: { name: 'Converted copies', note: 'Songs and videos on their way to the iPod. Deleted once they’re there.', group: 'rest' },
  ipod_databases: { name: 'iPod database copies', note: 'Saved before each change to the iPod, in case something goes wrong.', group: 'rest' },
  logs: { name: 'Logs', note: 'What Redock has been doing. The oldest part is dropped by itself.', group: 'rest' },
  window: { name: 'App window', note: 'What the window remembers, such as your theme.', group: 'rest' },
  other: { name: 'Other files', note: 'What Redock needs to work safely with the iPod.', group: 'rest' },
  trash: { name: 'Redock’s trash', note: 'Songs you removed from your library. Only you empty it.', group: 'rest' },
  backups: { name: 'iPod backups', note: 'In the folder you chose for them.', group: 'rest' },
}
const GROUPS: { id: Group; name: string; color: string }[] = [
  { id: 'cache', name: 'Cache', color: 'bg-chart-1' },
  { id: 'database', name: 'Database', color: 'bg-chart-2' },
  { id: 'undo', name: 'Originals for undo', color: 'bg-chart-3' },
  { id: 'rest', name: 'Everything else', color: 'bg-chart-other' },
]
/** Listed even when empty, since people look for them. */
const ALWAYS = new Set<Kind>(['database', 'covers', 'waveforms', 'lookups', 'trash', 'backups'])

export function Storage() {
  const storage = useStorage()
  const clear = useClearCache()
  const data = storage.data
  if (lost(storage).length) return <Failed small title="Storage couldn’t be measured" of={[storage]} />
  if (!data) return <Loading>Measuring</Loading>
  const parts: Part[] = GROUPS.map(({ id, name, color }) => {
    const value = data.places.filter((place) => PLACES[place.kind].group === id).reduce((sum, place) => sum + place.size_bytes, 0)
    return { key: id, name, value, shown: gigabytes(value), color }
  })
  const cached = data.places.filter((place) => place.cache)
  const kept = data.places.filter((place) => !place.cache)
  return (
    <div className="max-w-[44rem]">
      <section aria-label="Redock’s own data">
        <h2 className="type-section text-fg">Redock uses {gigabytes(data.total_bytes)} on this {system.computer}</h2>
        <p className="mt-0.5 type-body text-fg-tertiary">Not counting the app itself. {gigabytes(data.free_bytes)} is free on this drive. Kept in <span className="break-all text-fg-secondary select-text">{data.folder}</span></p>
        <div className="mt-4"><Parts label="What Redock keeps" parts={parts} /></div>

        <div className="mt-6 flex items-start gap-4">
          <div className="min-w-0 flex-1">
            <h3 className="type-section text-fg">Cache, {gigabytes(data.cache_bytes)}</h3>
            <p className="mt-0.5 type-body text-fg-tertiary">Safe to clear. Redock makes it again when it’s needed, so covers and waveforms take a little longer at first.</p>
          </div>
          <Button variant="secondary" disabled={clear.isPending || !data.cache_bytes} onClick={() => clear.mutate()}>{clear.isPending ? 'Clearing' : 'Clear the cache'}</Button>
        </div>
        {clear.error && <Alert tone="error" className="mt-2">{clear.error.message}</Alert>}
        {clear.data && !clear.isPending && !clear.error && <p role="status" className="mt-2 type-body text-fg">{outcome(clear.data.freed_bytes, clear.data.left)}</p>}
        <Places places={cached} />

        <h3 className="mt-6 type-section text-fg">Kept</h3>
        <Places places={kept} />
      </section>

      {data.elsewhere.length > 0 && (
        <section aria-label="In your own folders" className="mt-6">
          <h2 className="type-section text-fg">In your own folders</h2>
          <p className="mt-0.5 type-body text-fg-tertiary">Also made by Redock, but not part of the total above.</p>
          <Places places={data.elsewhere} />
        </section>
      )}
    </div>
  )
}

function outcome(freed: number, left: number): string {
  const stayed = left ? ` ${number(left)} ${left === 1 ? 'file was' : 'files were'} in use and stayed. Try again in a moment.` : ''
  return `${freed ? `Cleared ${gigabytes(freed)}.` : 'There was nothing to clear.'}${stayed}`
}

function Places({ places }: { places: StoragePlace[] }) {
  return (
    <ul className="mt-2">
      {places.filter((place) => place.size_bytes > 0 || ALWAYS.has(place.kind)).map(({ kind, path, size_bytes }) => (
        <li key={kind} className="flex items-start gap-4 border-t border-line-subtle py-2.5">
          <div className="min-w-0 flex-1">
            <p className="type-ui text-fg">{PLACES[kind].name}</p>
            <p className="type-body text-fg-tertiary">{PLACES[kind].note}</p>
            <p className="mt-0.5 type-meta break-all text-fg-quaternary select-text">{path}</p>
          </div>
          <span className="shrink-0 type-ui text-fg-secondary tabular-nums">{gigabytes(size_bytes)}</span>
        </li>
      ))}
    </ul>
  )
}
