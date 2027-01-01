import { useSyncExternalStore } from 'react'

export const ROUTES = ['library', 'add', 'ipod', 'playlists', 'changes', 'duplicates', 'tags', 'claude', 'settings'] as const
export type Route = (typeof ROUTES)[number]

/** `detail` picks something on the page, such as one change. */
export function go(route: Route, detail?: number) {
  window.location.hash = detail === undefined ? route : `${route}/${detail}`
}

function subscribe(changed: () => void) {
  window.addEventListener('hashchange', changed)
  return () => window.removeEventListener('hashchange', changed)
}

export function useRoute(): { route: Route; detail: number | null } {
  const [name, detail] = useSyncExternalStore(subscribe, () => window.location.hash).slice(1).split('/')
  return { route: ROUTES.find((route) => route === name) ?? 'library', detail: detail ? Number(detail) : null }
}
