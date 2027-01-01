import type { Connection } from '../api/client'

let connection: Connection | null = null
const told = new Set<string>()

export function tellService(next: Connection) {
  connection = next
}

/** Puts something that went wrong here into the log, once. Settings can copy it. */
export function noteProblem(what: string) {
  const message = what.slice(0, 4000)
  if (!connection || told.has(message) || told.size > 50) return
  told.add(message)
  // If the service can't be reached, there is no log to write to.
  void connection.api.POST('/api/v1/logs', { body: { message } }).catch(() => undefined)
}

const words = (error: unknown) => (error instanceof Error ? (error.stack ?? error.message) : String(error))

export function watchForProblems() {
  window.addEventListener('error', (event) => noteProblem(words(event.error ?? event.message)))
  window.addEventListener('unhandledrejection', (event) => noteProblem(words(event.reason)))
}
