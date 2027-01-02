import { useEffect, useSyncExternalStore } from 'react'
import type { Status } from '../api/client'

const DAY = 86_400_000
const LATER = 3 * DAY
const SOON = 10_000
const RELEASES = 'https://github.com/sushilburagute/Redock/releases'

export interface Update {
  /** `off` is a copy that can't update itself. `ready` is downloaded, and waits for a change to finish. */
  step: 'off' | 'idle' | 'checking' | 'newest' | 'found' | 'downloading' | 'ready' | 'installing'
  version: string | null
  done: number
  total: number
  problem: string | null
  /** The owner chose Later, so only Settings shows it. */
  hidden: boolean
}

let update: Update = { step: 'off', version: null, done: 0, total: 0, problem: null, hidden: false }
let checked = 0
let reopen: () => void = () => undefined
const listeners = new Set<() => void>()

function set(part: Partial<Update>) {
  update = { ...update, ...part }
  listeners.forEach((listener) => listener())
}

export function useUpdate(): Update {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, () => update)
}

const WORDS: Record<string, string> = {
  check_failed: 'Redock couldn’t look for updates. Check your internet connection, then try again.',
  download_failed: 'The download didn’t finish. Check your internet connection, then try again.',
  not_genuine: 'The download isn’t a genuine Redock update, so it wasn’t installed. Try again later.',
  install_failed: 'The update couldn’t be installed. You still have the version you had. Try again, or download it from the Releases page.',
}
/** What the app gives as the reason, in words. */
export const inWords = (reason: unknown) => WORDS[String(reason)] ?? 'The update didn’t work. Try again, or download it from the Releases page.'

export const releasePage = (version: string | null) => (version ? `${RELEASES}/tag/v${version}` : RELEASES)

/** Closing Redock would cut these off. Listening for duplicates goes on by itself next time. */
export function working(status: Pick<Status, 'jobs' | 'ipod'> | undefined): boolean {
  return Boolean(status?.ipod?.reading || status?.jobs.some((job) => job.kind !== 'recognize'))
}

/** Whether this version was put off less than three days ago. `kept` is what `later` saved. */
export function putOff(kept: string | null, version: string, now: number): boolean {
  const [which, at] = (kept ?? '').split(' ')
  return which === version && now - Number(at) < LATER
}

const AUTOMATIC = 'update-checks'
const PUT_OFF = 'update-later'
export const checksByItself = () => localStorage.getItem(AUTOMATIC) !== 'off'
export const setChecksByItself = (on: boolean) => localStorage.setItem(AUTOMATIC, on ? 'on' : 'off')

async function ask<T>(command: string, sent?: Record<string, unknown>): Promise<T> {
  const { invoke } = await import('@tauri-apps/api/core')
  return invoke<T>(command, sent)
}

/** If Redock looks `byItself` and can't, it says nothing. */
export async function checkForUpdate(byItself = false) {
  if (update.step !== 'idle' && update.step !== 'newest' && update.step !== 'found') return
  const before = update.step
  checked = Date.now()
  if (!byItself) set({ step: 'checking', problem: null })
  try {
    const version = await ask<string | null>('check_for_update')
    // The owner may have pressed something meanwhile.
    if (update.step !== (byItself ? before : 'checking')) return
    if (version) set({ step: 'found', version, problem: null, hidden: byItself ? putOff(localStorage.getItem(PUT_OFF), version, Date.now()) : true })
    else set({ step: 'newest', version: null, problem: null })
  } catch (reason) {
    if (byItself) checked = 0 // So it tries again in an hour, not tomorrow.
    else set({ step: before, problem: inWords(reason) })
  }
}

export function later() {
  localStorage.setItem(PUT_OFF, `${update.version} ${Date.now()}`)
  set({ hidden: true })
}

/** Downloads it, then installs it, unless something began meanwhile that has to finish first. */
export async function startUpdate(isWorking: () => boolean) {
  if (update.step !== 'found') return
  set({ step: 'downloading', done: 0, total: 0, problem: null })
  try {
    const { Channel } = await import('@tauri-apps/api/core')
    const progress = new Channel<{ done: number; total: number | null }>()
    progress.onmessage = ({ done, total }) => set({ done, total: total ?? 0 })
    await ask('download_update', { progress })
  } catch (reason) {
    return set({ step: 'found', problem: inWords(reason), hidden: false })
  }
  set({ step: 'ready', hidden: false })
  if (!isWorking()) await installUpdate()
}

/** Closes Redock. Coming back from this means that it failed, with the service already closed. */
export async function installUpdate() {
  if (update.step !== 'ready') return
  set({ step: 'installing', problem: null })
  try {
    await ask('install_update')
  } catch (reason) {
    set({ step: 'found', problem: inWords(reason), hidden: false })
    reopen()
  }
}

/** Looks shortly after Redock opens, then once a day. `onReopen` starts the service again. */
export function useUpdateChecks(onReopen: () => void) {
  useEffect(() => { reopen = onReopen }, [onReopen])
  useEffect(() => {
    if (!('__TAURI_INTERNALS__' in window)) return
    const look = () => { if (checksByItself() && Date.now() - checked > DAY) void checkForUpdate(true) }
    void ask<boolean>('can_update').then((can) => { if (can && update.step === 'off') set({ step: 'idle' }) }, () => undefined)
    const first = setTimeout(look, SOON)
    const often = setInterval(look, DAY / 24)
    return () => {
      clearTimeout(first)
      clearInterval(often)
    }
  }, [])
}
