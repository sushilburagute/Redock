import { useSyncExternalStore } from 'react'

/** Named for the two finishes the iPod Classic came in. */
export type Finish = 'match' | 'silver' | 'black'

const KEY = 'finish'
const dark = window.matchMedia('(prefers-color-scheme: dark)')
const listeners = new Set<() => void>()

function chosen(): Finish {
  const saved = localStorage.getItem(KEY)
  return saved === 'silver' || saved === 'black' ? saved : 'match'
}

export function applyFinish() {
  const finish = chosen()
  document.documentElement.dataset.finish = finish === 'match' ? (dark.matches ? 'black' : 'silver') : finish
}

dark.addEventListener('change', applyFinish)

export function setFinish(finish: Finish) {
  localStorage.setItem(KEY, finish)
  applyFinish()
  listeners.forEach((listener) => listener())
}

export function useFinish(): Finish {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, chosen)
}
