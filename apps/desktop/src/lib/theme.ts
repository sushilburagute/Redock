import { useSyncExternalStore } from 'react'

export type Theme = 'match' | 'dark' | 'light'

const KEY = 'theme'
const dark = window.matchMedia('(prefers-color-scheme: dark)')
const listeners = new Set<() => void>()

function chosen(): Theme {
  const saved = localStorage.getItem(KEY)
  if (saved === 'dark' || saved === 'light' || saved === 'match') return saved
  // Before this there were two finishes, named for the colours the iPod Classic came in.
  return ({ black: 'dark', silver: 'light' } as const)[localStorage.getItem('finish') ?? ''] ?? 'match'
}

export function applyTheme() {
  const theme = chosen()
  const shown = theme === 'match' ? (dark.matches ? 'dark' : 'light') : theme
  document.documentElement.classList.toggle('dark', shown === 'dark')
  document.documentElement.classList.toggle('light', shown === 'light')
}

dark.addEventListener('change', applyTheme)

export function setTheme(theme: Theme) {
  localStorage.setItem(KEY, theme)
  applyTheme()
  listeners.forEach((listener) => listener())
}

export function useTheme(): Theme {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, chosen)
}
