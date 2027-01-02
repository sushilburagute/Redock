import type { Job } from '../../api/client'
import { useStatus } from '../../api/queries'
import { Meter } from '../../components/Meter'
import { litContacts } from '../../lib/dock'
import { secondsLeft, timeLeft } from '../../lib/eta'
import { number } from '../../lib/format'

/** The scan that reads a music folder for the first time, while it's running. */
export function useFirstScan(): Job | undefined {
  const status = useStatus().data
  return status?.library?.last_scan === null ? status.jobs.find((job) => job.kind === 'scan') : undefined
}

/** Fills the page while there is nothing else to show on it. */
export function FirstScan({ job }: { job: Job }) {
  const { done, total, detail } = job
  return (
    <section aria-label="Reading your music folder" className="grid min-h-0 flex-1 overflow-y-auto px-6 pt-6 pb-[9vh]">
      <div className="m-auto w-full max-w-[26rem]">
        <h2 className="type-ui text-fg-tertiary">{total ? 'Reading your songs' : 'Looking for songs'}</h2>
        <p className="mt-1 flex items-baseline gap-2.5">
          <span className="type-figure text-fg">{number(done)}</span>
          {total > 0 && <span className="type-section font-normal text-fg-tertiary">of {number(total)}</span>}
        </p>
        <div role="progressbar" aria-label="Songs read" aria-valuemin={0} aria-valuemax={total || undefined} aria-valuenow={total ? done : undefined} className="mt-4">
          <Meter waiting={!total} lit={litContacts(done, total)} color="bg-brand" className="w-full justify-between [&_span]:h-5 [&_span]:w-1.5 [&>i]:justify-between" />
        </div>
        <div className="mt-3 flex h-4 justify-between gap-6 type-meta text-fg-tertiary">
          <p className="truncate" title={detail}>{detail}</p>
          <p className="shrink-0">{timeLeft(secondsLeft(job))}</p>
        </div>
        <p className="mt-6 type-body text-pretty">Your songs appear here when it’s done. You can look around meanwhile.</p>
      </div>
    </section>
  )
}
