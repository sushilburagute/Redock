import { useSyncExternalStore } from 'react'

export const ROUTES = ['library', 'ipod', 'duplicates', 'tags', 'claude', 'settings'] as const
export type Route = (typeof ROUTES)[number]

export function go(route: Route) {
  window.location.hash = route
}

function current(): Route {
  const name = window.location.hash.slice(1)
  return ROUTES.find((route) => route === name) ?? 'library'
}

function subscribe(changed: () => void) {
  window.addEventListener('hashchange', changed)
  return () => window.removeEventListener('hashchange', changed)
}

export const useRoute = () => useSyncExternalStore(subscribe, current)
