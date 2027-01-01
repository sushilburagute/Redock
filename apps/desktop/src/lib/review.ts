import { useSyncExternalStore } from 'react'

let open: number | null = null
const listeners = new Set<() => void>()

/** Shows a change beside the page it came from, so nobody has to leave it to decide. */
export function review(id: number | null) {
  open = id
  listeners.forEach((listener) => listener())
}

export function useReviewing(): number | null {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, () => open)
}
