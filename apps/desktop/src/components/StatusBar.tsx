import { ArrowsClockwise, DeviceMobile, Eject, HardDrives } from '@phosphor-icons/react'
import { useState } from 'react'
import { useActions, useBatchActions, useStatus } from '../api/queries'
import type { Status } from '../api/client'
import { cn } from '../lib/cn'
import { CONTACTS, litContacts } from '../lib/dock'
import { ago, gigabytes, number, songs } from '../lib/format'
import { secondsLeft, timeLeft } from '../lib/eta'
import { go } from '../lib/route'
import { Dot } from './Dot'
import { SyncCard } from './SyncCard'
import { Meter } from './Meter'
import { Button } from './ui/button'

/** A small window keeps the icons and leaves out their words. */
const WORDS = 'max-[1120px]:sr-only'

/**
 * The music drive on the left, the iPod on the right, and between them a meter with one
 * mark for each of the 30 contacts in a dock connector. A mark lights for each thirtieth
 * of the songs that match.
 */
export function StatusBar() {
  const status = useStatus().data
  if (!status) return null
  const { library, ipod, match, jobs } = status
  const joined = Boolean(library?.online && ipod?.connected)
  const total = match.both + match.only_in_library + match.only_on_ipod
  const reading = jobs.find((job) => (job.kind === 'scan' || job.kind === 'batch') && job.total > 0)
  const lit = reading ? litContacts(reading.done, reading.total) : litContacts(match.both, total)
  const color = reading ? 'bg-brand' : lit === CONTACTS ? 'bg-success' : 'bg-fg-tertiary'

  return (
    <footer className="grid h-8 shrink-0 grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-4 px-2.5 type-meta text-fg-tertiary">
      <LibrarySide status={status} />
      <SyncCard status={status}>
      <button
        type="button"
        onClick={() => go('ipod')}
        className="flex h-[22px] items-center gap-2.5 rounded-md px-2 transition-colors ease-out hover:bg-surface-3 hover:text-fg"
        aria-label={`${summary(status)} Compare the library and the iPod.`}
      >
        <Meter lit={lit} color={color} className={cn('max-[1120px]:hidden', !joined && !reading && 'opacity-50')} />
        {summary(status)}
        {ipod?.last_synced && !jobs.length && <span className="text-fg-quaternary max-[1120px]:hidden">Synced {ago(ipod.last_synced)}</span>}
      </button>
      </SyncCard>
      <IPodSide status={status} />
    </footer>
  )
}

function summary({ library, ipod, match, jobs }: Status): string {
  const scan = jobs.find((job) => job.kind === 'scan')
  if (scan) return scan.total ? `Reading song ${number(scan.done)} of ${number(scan.total)}` : 'Looking for songs'
  const batch = jobs.find((job) => job.kind === 'batch')
  if (batch) return [batch.total ? `${batch.message}, ${number(batch.done)} of ${number(batch.total)}` : batch.message || 'Starting the change', timeLeft(secondsLeft(batch)).toLowerCase()].filter(Boolean).join(', ')
  if (ipod?.reading) return 'Reading the iPod'
  if (!library) return 'No music folder yet'
  if (!ipod) return 'Connect your iPod to compare'
  const total = match.both + match.only_in_library + match.only_on_ipod
  if (match.both === total) return `All ${songs(total)} match`
  return `${number(match.both)} of ${songs(total)} match`
}

function LibrarySide({ status: { library, jobs, last_scan_problem } }: { status: Status }) {
  const { scan } = useActions()
  if (!library) return <span />
  const listening = jobs.find((job) => job.kind === 'recognize' && job.total > 0)
  const scanning = jobs.some((job) => job.kind === 'scan')
  const wrong = !library.online || (last_scan_problem && !scanning)
  const detail = !library.online
    ? 'Drive not connected. Your songs are still listed.'
    : last_scan_problem && !scanning
      ? last_scan_problem
      : listening
        ? `Listening for duplicates, ${number(listening.total - listening.done)} to go`
        : songs(library.songs)
  return (
    <div className="flex min-w-0 items-center gap-1.5 pl-1.5">
      <Dot state={!library.online ? 'bad' : wrong ? 'warning' : 'good'} />
      <HardDrives size={14} className="shrink-0" />
      <span className="max-w-40 shrink-0 truncate font-ui text-fg-secondary" title={library.path}>{library.path.split(/[\\/]/).filter(Boolean).at(-1)}</span>
      <span className={cn('truncate', !library.online ? 'text-danger' : wrong && 'text-warning')} title={detail}>{detail}</span>
      {library.online && !scanning && <Button variant="ghost" size="xs" title="Scan again" onClick={() => scan.mutate()}><ArrowsClockwise size={12} weight="bold" /><span className={WORDS}>Scan again</span></Button>}
    </div>
  )
}

function IPodSide({ status: { ipod, jobs } }: { status: Status }) {
  const { readIPod } = useActions()
  const { eject } = useBatchActions()
  const [ejected, setEjected] = useState(false)
  const busy = ipod?.reading || jobs.some((job) => job.kind === 'batch')
  const lost = ipod?.connected && ipod.lost_songs > 0
  const detail = ejected && !ipod?.connected ? 'Safe to unplug'
    : eject.error && ipod?.connected ? eject.error.message
    : ipod?.problem ?? (
      lost ? `${songs(ipod.lost_songs)} removed by another program`
        : ipod?.connected ? `${songs(ipod.songs)}, ${gigabytes(ipod.free_bytes)} free`
        : ipod?.last_read ? `Not connected. Last read ${ago(ipod.last_read)}.`
        : 'Not connected'
    )
  return (
    <div className="flex min-w-0 items-center justify-end gap-1.5 pr-1.5">
      {!busy && <Button variant="ghost" size="xs" title={ipod?.connected ? 'Read again' : 'Look for iPod'} onClick={() => readIPod.mutate()}><ArrowsClockwise size={12} weight="bold" /><span className={WORDS}>{ipod?.connected ? 'Read again' : 'Look for iPod'}</span></Button>}
      {!busy && ipod?.connected && (
        <Button variant="ghost" size="xs" title="Eject" onClick={() => eject.mutate(undefined, { onSuccess: () => setEjected(true) })}><Eject size={12} weight="bold" /><span className={WORDS}>Eject</span></Button>
      )}
      <Dot state={ipod?.problem || eject.error ? 'bad' : lost ? 'warning' : ipod?.connected ? 'good' : 'off'} />
      <DeviceMobile size={14} className="shrink-0" />
      <span className="max-w-40 shrink-0 truncate font-ui text-fg-secondary" title={ipod?.name}>{ipod?.name || 'iPod'}</span>
      <span className={cn('truncate', ipod?.problem || eject.error ? 'text-danger' : lost && 'text-warning')} title={detail}>{detail}</span>
    </div>
  )
}
