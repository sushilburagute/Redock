import type { Job } from '../api/client'

/** Too soon to tell before this, and a wild guess is worse than none. */
const SETTLE_SECONDS = 5

/** Seconds left of what a job is doing now, from how fast it has gone so far. */
export function secondsLeft({ done, total, since }: Pick<Job, 'done' | 'total' | 'since'>, now = Date.now() / 1000): number | null {
  const taken = now - since
  if (!since || !done || done >= total || taken < SETTLE_SECONDS) return null
  return (taken / done) * (total - done)
}

export function timeLeft(seconds: number | null): string {
  if (seconds === null) return ''
  if (seconds < 50) return 'Less than a minute left'
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `About ${Math.max(1, minutes)} min left`
  const hours = Math.floor(minutes / 60)
  return `About ${hours} h ${minutes % 60} min left`
}
