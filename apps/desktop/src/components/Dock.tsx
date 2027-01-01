import { useActions, useBatchActions, useStatus } from '../api/queries'
import { useState } from 'react'
import type { Status } from '../api/client'
import { CONTACTS, litContacts } from '../lib/dock'
import { ago, gigabytes, number, songs } from '../lib/format'
import { go } from '../lib/route'

/**
 * The dock connector: the music drive on one side, the iPod on the other, and 30 gold
 * contacts between them. A contact lights for each thirtieth of the songs that match.
 */
export function Dock() {
  const status = useStatus().data
  if (!status) return null
  const { library, ipod, match, jobs } = status
  const joined = Boolean(library?.online && ipod?.connected)
  const total = match.both + match.only_in_library + match.only_on_ipod
  const reading = jobs.find((job) => job.kind === 'scan' && job.total > 0)
  const lit = reading ? litContacts(reading.done, reading.total) : litContacts(match.both, total)

  return (
    <footer className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-6 border-t border-shell-edge bg-shell px-5 py-3">
      <LibrarySide status={status} />
      <button
        type="button"
        onClick={() => go('ipod')}
        className="group flex flex-col items-center gap-1.5 rounded-md px-2"
        aria-label={`${summary(status)} Compare the library and the iPod.`}
      >
        <span className="flex items-stretch" aria-hidden>
          <Plug side="left" apart={!joined} />
          <span className="flex h-6 items-center gap-[3px] bg-[#15191b] px-2.5">
            {Array.from({ length: CONTACTS }, (_, pin) => (
              <span
                key={pin}
                className={`h-3.5 w-[5px] rounded-[1px] transition-colors duration-300 ${pin < lit ? 'bg-[#dcae52]' : 'bg-[#474d50]'}`}
                style={{ transitionDelay: `${pin * 12}ms` }}
              />
            ))}
          </span>
          <Plug side="right" apart={!joined} />
        </span>
        <span className="text-sm group-hover:underline">{summary(status)}</span>
      </button>
      <IPodSide status={status} />
    </footer>
  )
}

/** The metal ends of the connector. They pull away when either side isn't there. */
function Plug({ side, apart }: { side: 'left' | 'right'; apart: boolean }) {
  const away = side === 'left' ? '-translate-x-2' : 'translate-x-2'
  return (
    <span
      className={`w-5 bg-linear-to-b from-[#eef1f2] to-[#a4acaf] transition-transform duration-500 ${side === 'left' ? 'rounded-l-[5px]' : 'rounded-r-[5px]'} ${apart ? away : ''}`}
    />
  )
}

function summary({ library, ipod, match, jobs }: Status): string {
  const scan = jobs.find((job) => job.kind === 'scan')
  if (scan) return scan.total ? `Reading song ${number(scan.done)} of ${number(scan.total)}` : 'Looking for songs'
  const batch = jobs.find((job) => job.kind === 'batch')
  if (batch) return batch.total ? `${batch.message}, ${number(batch.done)} of ${number(batch.total)}` : batch.message || 'Starting the change'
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
  return (
    <div className="flex min-w-0 items-center gap-3">
      <div className="min-w-0">
        <p className="truncate font-semibold" title={library.path}>{library.path.split(/[\\/]/).filter(Boolean).at(-1)}</p>
        <p className={`truncate text-sm ${library.online ? 'text-ink-soft' : 'text-hold'}`}>
          {!library.online
            ? 'Drive not connected. Your songs are still listed.'
            : last_scan_problem && !scanning
              ? last_scan_problem
              : listening
                ? `Listening for duplicates, ${number(listening.total - listening.done)} to go`
                : songs(library.songs)}
        </p>
      </div>
      {library.online && !scanning && <QuietButton onClick={() => scan.mutate()}>Scan again</QuietButton>}
    </div>
  )
}

function IPodSide({ status: { ipod, jobs } }: { status: Status }) {
  const { readIPod } = useActions()
  const { eject } = useBatchActions()
  const [ejected, setEjected] = useState(false)
  const busy = ipod?.reading || jobs.some((job) => job.kind === 'batch')
  const safe = ejected && !ipod?.connected
  return (
    <div className="flex min-w-0 items-center justify-end gap-3 text-right">
      {!busy && <QuietButton onClick={() => readIPod.mutate()}>{ipod?.connected ? 'Read again' : 'Look for iPod'}</QuietButton>}
      {!busy && ipod?.connected && (
        <QuietButton onClick={() => eject.mutate(undefined, { onSuccess: () => setEjected(true) })}>Eject</QuietButton>
      )}
      <div className="min-w-0">
        <p className="truncate font-semibold">{ipod?.name || 'iPod'}</p>
        <p className={`truncate text-sm ${ipod?.problem || eject.error || (ipod?.connected && ipod.lost_songs > 0) ? 'text-hold' : 'text-ink-soft'}`}>
          {safe ? 'Safe to unplug' : eject.error && ipod?.connected ? eject.error.message : ipod?.problem ??
            (ipod?.connected && ipod.lost_songs > 0 ? `${songs(ipod.lost_songs)} removed by another program` : null) ??
            (ipod?.connected
              ? `${songs(ipod.songs)}, ${gigabytes(ipod.free_bytes)} free`
              : ipod?.last_read
                ? `Not connected. Last read ${ago(ipod.last_read)}.`
                : 'Not connected')}
        </p>
      </div>
    </div>
  )
}

function QuietButton({ onClick, children }: { onClick: () => void; children: string }) {
  return (
    <button type="button" onClick={onClick} className="shrink-0 rounded-md px-2 py-1 text-sm text-ink-soft hover:bg-shell-edge/40 hover:text-ink">
      {children}
    </button>
  )
}
