import { useSyncExternalStore } from 'react'

export const ROUTES = ['coverflow', 'library', 'analytics', 'add', 'ipod', 'playlists', 'videos', 'changes', 'duplicates', 'tags', 'claude', 'settings'] as const
export type Route = (typeof ROUTES)[number]

/** `detail` picks something on the page, such as one change. */
export function go(route: Route, detail?: number | string) {
  window.location.hash = detail === undefined ? route : `${route}/${detail}`
}

function subscribe(changed: () => void) {
  window.addEventListener('hashchange', changed)
  return () => window.removeEventListener('hashchange', changed)
}

/** What `detail` says, for pages that name their parts. */
export function usePart(): string | undefined {
  return useSyncExternalStore(subscribe, () => window.location.hash).split('/')[1]
}

export function useRoute(): { route: Route; detail: number | null } {
  const [name, detail] = useSyncExternalStore(subscribe, () => window.location.hash).slice(1).split('/')
  return { route: ROUTES.find((route) => route === name) ?? 'coverflow', detail: detail ? Number(detail) : null }
}
