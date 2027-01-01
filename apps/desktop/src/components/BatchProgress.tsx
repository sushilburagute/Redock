import { Warning } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import type { Job } from '../api/client'
import { secondsLeft, timeLeft } from '../lib/eta'
import { number } from '../lib/format'
import { Button } from './ui/button'

/**
 * What a change is doing right now: the step, the song, how far, and how long is left.
 * Videos are counted in seconds of film, which only means something as a percentage.
 */
export function BatchProgress({ job, onStop }: { job: Job; onStop: () => void }) {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => clearInterval(timer)
  }, [])
  const left = timeLeft(secondsLeft(job, now))
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <p role="status" className="truncate type-ui text-fg">{job.message || 'Starting'}</p>
        {job.total > 0 && <p className="shrink-0 type-meta text-fg-tertiary">{job.message === 'Preparing videos' ? `${Math.floor((job.done / job.total) * 100)}%` : `${number(job.done)} of ${number(job.total)}`}</p>}
      </div>
      <progress value={job.total ? job.done : undefined} max={job.total || undefined} aria-label="Progress" className="mt-2 w-full" />
      <div className="mt-2 flex items-baseline justify-between gap-3 type-meta text-fg-tertiary">
        <p className="min-w-0 truncate" title={job.detail}>{job.detail || 'Getting ready'}</p>
        <p className="shrink-0">{left || (job.total > 0 ? 'Working out how long' : '')}</p>
      </div>
      <div className="mt-3 flex items-center justify-between gap-3">
        <p className="flex items-center gap-1.5 type-meta text-warning"><Warning weight="fill" size={14} className="shrink-0" />Keep the iPod and your music drive connected.</p>
        <Button variant="secondary" size="sm" onClick={onStop}>Stop</Button>
      </div>
    </div>
  )
}
