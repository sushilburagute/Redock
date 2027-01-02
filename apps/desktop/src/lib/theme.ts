import { useSyncExternalStore } from 'react'
import { ACCENTS, MODES, THEMES, type Look, type Mode } from './looks'

/** `theme` was the only choice once, and held what is now the mode. */
const KEYS = { mode: 'theme', theme: 'palette', accent: 'accent', covers: 'cover-colors', spread: 'cover-spread' } as const
const system = window.matchMedia('(prefers-color-scheme: dark)')
const listeners = new Set<() => void>()

const oneOf = <T extends string>(saved: string | null, known: readonly T[], otherwise: T): T => known.find((one) => one === saved) ?? otherwise

function read(): Look {
  // Before that there were two finishes, named for the colours the iPod Classic came in.
  const finish = ({ black: 'dark', silver: 'light' } as const)[localStorage.getItem('finish') ?? '']
  return {
    mode: oneOf(localStorage.getItem(KEYS.mode), MODES, finish ?? 'match'),
    theme: oneOf(localStorage.getItem(KEYS.theme), THEMES.map(([id]) => id), 'redock'),
    accent: oneOf(localStorage.getItem(KEYS.accent), ACCENTS.map(([id]) => id), 'theme'),
    covers: localStorage.getItem(KEYS.covers) !== 'off',
    spread: localStorage.getItem(KEYS.spread) !== 'off',
  }
}

let look = read()

const sideOf = (mode: Mode) => (mode === 'match' ? (system.matches ? 'dark' : 'light') : mode)

function mark(name: string, value: string | null) {
  if (value === null) document.documentElement.removeAttribute(name)
  else document.documentElement.setAttribute(name, value)
}

export function applyTheme() {
  const side = sideOf(look.mode)
  document.documentElement.classList.toggle('dark', side === 'dark')
  document.documentElement.classList.toggle('light', side === 'light')
  mark('data-theme', look.theme === 'redock' ? null : look.theme)
  mark('data-accent', look.accent === 'theme' ? null : look.accent)
  listeners.forEach((listener) => listener())
  void paintWindow()
}

let shown = false

/**
 * Gives the window behind the page the same colour, which shows while it's being resized.
 * The window starts hidden, and this shows it once it has the right one, so it never flashes.
 */
async function paintWindow() {
  if (!('__TAURI_INTERNALS__' in window)) return
  const { getCurrentWebviewWindow } = await import('@tauri-apps/api/webviewWindow')
  const current = getCurrentWebviewWindow()
  const canvas = getComputedStyle(document.documentElement).getPropertyValue('--bg-canvas').trim()
  try {
    await current.setBackgroundColor(canvas as `#${string}`)
  } finally {
    if (!shown) await current.show()
    shown = true
  }
}

system.addEventListener('change', applyTheme)

export function setLook(part: Partial<Look>) {
  look = { ...look, ...part }
  localStorage.setItem(KEYS.mode, look.mode)
  localStorage.setItem(KEYS.theme, look.theme)
  localStorage.setItem(KEYS.accent, look.accent)
  localStorage.setItem(KEYS.covers, look.covers ? 'on' : 'off')
  localStorage.setItem(KEYS.spread, look.spread ? 'on' : 'off')
  applyTheme()
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

export const getLook = () => look
export const useLook = (): Look => useSyncExternalStore(subscribe, () => look)
/** The side that's showing now, whether it was chosen or matches the system. */
export const useSide = () => useSyncExternalStore(subscribe, () => sideOf(look.mode))
