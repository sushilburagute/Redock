export function length(milliseconds: number): string {
  const total = Math.round(milliseconds / 1000)
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = String(total % 60).padStart(2, '0')
  return hours ? `${hours}:${String(minutes).padStart(2, '0')}:${seconds}` : `${minutes}:${seconds}`
}

export const number = (value: number) => value.toLocaleString()

export const songs = (n: number) => `${number(n)} ${n === 1 ? 'song' : 'songs'}`

export const videos = (n: number) => `${number(n)} ${n === 1 ? 'video' : 'videos'}`

export function gigabytes(bytes: number): string {
  if (bytes < 1e9) return `${Math.ceil(bytes / 1e6).toLocaleString()} MB`
  return `${(bytes / 1e9).toLocaleString(undefined, { maximumFractionDigits: bytes < 1e10 ? 1 : 0 })} GB`
}

/** "just now", "5 minutes ago", "yesterday", then a date. */
export function ago(unixSeconds: number, now = Date.now()): string {
  const seconds = Math.round(now / 1000) - unixSeconds
  const relative = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return relative.format(-Math.floor(seconds / 60), 'minute')
  if (seconds < 86_400) return relative.format(-Math.floor(seconds / 3600), 'hour')
  if (seconds < 7 * 86_400) return relative.format(-Math.floor(seconds / 86_400), 'day')
  return new Date(unixSeconds * 1000).toLocaleDateString(undefined, { dateStyle: 'medium' })
}
