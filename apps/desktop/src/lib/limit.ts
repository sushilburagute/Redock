/**
 * Runs a few things at once and keeps the rest waiting. The newest goes first, because
 * that's what the owner has just scrolled to. What is no longer wanted never starts.
 */
export function limit(most: number) {
  const waiting: (() => void)[] = []
  let running = 0
  const next = () => {
    while (running < most && waiting.length) waiting.pop()?.()
  }
  return <T>(work: () => Promise<T>, signal: AbortSignal) =>
    new Promise<T>((resolve, reject) => {
      const start = () => {
        signal.removeEventListener('abort', leave)
        running += 1
        work().then(resolve, reject).finally(() => {
          running -= 1
          next()
        })
      }
      const leave = () => {
        waiting.splice(waiting.indexOf(start), 1)
        reject(signal.reason)
      }
      if (signal.aborted) return reject(signal.reason)
      signal.addEventListener('abort', leave, { once: true })
      waiting.push(start)
      next()
    })
}
