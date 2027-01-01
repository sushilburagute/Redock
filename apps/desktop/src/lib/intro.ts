import { useSyncExternalStore } from 'react'

const KEY = 'introduced'
const listeners = new Set<() => void>()
let replaying = false

const tell = () => listeners.forEach((listener) => listener())

/** Opens the introduction again. Settings offers this, since people skip it the first time. */
export function replayIntro() {
  replaying = true
  tell()
}

export function finishIntro() {
  replaying = false
  localStorage.setItem(KEY, 'yes')
  tell()
}

/** Shown before the first music folder is chosen, and never in the way of anyone who has one. */
export function useIntro(newHere: boolean): boolean {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    () => replaying || (newHere && localStorage.getItem(KEY) !== 'yes'),
  )
}
