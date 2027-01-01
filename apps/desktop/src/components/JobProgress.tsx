import type { Job } from '../api/client'
import { number } from '../lib/format'
import { Button } from './ui/button'

/** How far some work has come, and a way to stop it. */
export function JobProgress({ job, idle = 'Starting', note = '', onStop }: { job: Job; idle?: string; note?: string; onStop: () => void }) {
  return (
    <div className="flex flex-1 items-center gap-4">
      <div className="flex-1">
        <p role="status" className="type-ui">{job.message || idle}{job.total > 0 && `, ${number(job.done)} of ${number(job.total)}`}{note}</p>
        <progress value={job.total ? job.done : undefined} max={job.total || undefined} aria-label="Progress" className="mt-2 w-full" />
      </div>
      <Button variant="secondary" onClick={onStop}>Stop</Button>
    </div>
  )
}
