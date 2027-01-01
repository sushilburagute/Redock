import { useSyncExternalStore } from 'react'

export interface Toast {
  id: number
  text: string
  wrong: boolean
}

let toast: Toast | null = null
let timer: ReturnType<typeof setTimeout>
const listeners = new Set<() => void>()
const tell = () => listeners.forEach((listener) => listener())

/** Says what just happened, for a few seconds. For things with no place of their own. */
export function say(text: string, wrong = false) {
  clearTimeout(timer)
  toast = { id: (toast?.id ?? 0) + 1, text, wrong }
  tell()
  timer = setTimeout(() => {
    toast = null
    tell()
  }, wrong ? 7000 : 3500)
}

export function useToast(): Toast | null {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, () => toast)
}
