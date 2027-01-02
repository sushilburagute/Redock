import createClient, { type Client } from 'openapi-fetch'
import type { components, paths } from './generated/schema'

export type Song = components['schemas']['Song']
export type Status = components['schemas']['Status']
export type Comparison = components['schemas']['Comparison']
export type TagProblem = components['schemas']['TagProblem']
export type DuplicateGroup = components['schemas']['DuplicateSongs']
export type ClaudeConnection = components['schemas']['ClaudeConnection']
export type BatchSummary = components['schemas']['BatchSummary']
export type BatchDetail = components['schemas']['BatchDetail']
export type BatchItem = components['schemas']['ItemInfo']
export type TagValue = string | number | boolean
export type Backup = components['schemas']['Backup']
export type Playlist = components['schemas']['PlaylistInfo']
export type FoundPlaylist = components['schemas']['FoundPlaylist']
export type VideoList = components['schemas']['VideoList']
export type Video = components['schemas']['VideoInfo']
export type VideoDetails = components['schemas']['VideoDetails']
export type NewSong = components['schemas']['NewSong']
export type FoundTags = components['schemas']['FoundTags']
export type StyleChoice = Required<components['schemas']['StyleChoice']>
export type OnlineChoice = Required<components['schemas']['OnlineChoice']>
export type StoragePlace = components['schemas']['StoragePlace']
export type Job = components['schemas']['JobInfo']

export interface Connection {
  base: string
  api: Client<paths>
}

/** Inside Tauri the app hands over the address and token, after starting the service `again` if asked. In a browser, Vite does. */
export async function connect(again = false): Promise<Connection> {
  const { port, token } = await address(again)
  const base = `http://127.0.0.1:${port}`
  return { base, api: createClient<paths>({ baseUrl: base, headers: { Authorization: `Bearer ${token}` } }) }
}

async function address(again: boolean): Promise<{ port: number; token: string }> {
  if ('__TAURI_INTERNALS__' in window) {
    const { invoke } = await import('@tauri-apps/api/core')
    return invoke(again ? 'restart_service' : 'service_address')
  }
  // Never true in a release: only the dev server and the browser tests set the mode.
  if ((import.meta.env.DEV || import.meta.env.MODE === 'test') && import.meta.env.VITE_REDOCK_TOKEN) {
    return { port: Number(import.meta.env.VITE_REDOCK_PORT ?? 47600), token: import.meta.env.VITE_REDOCK_TOKEN }
  }
  throw new Error('not_in_app')
}

export const STOPPED = 'Redock stopped answering. Restart it to carry on.'

/** The service explains its own errors. Anything else means it couldn't be reached. */
export async function unwrap<T>(request: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await request.catch(() => {
    throw new Error(STOPPED)
  })
  if (response.ok) return data as T
  const detail = (error as { detail?: unknown } | undefined)?.detail
  throw new Error(typeof detail === 'string' ? detail : 'That didn’t work. Try again.')
}
