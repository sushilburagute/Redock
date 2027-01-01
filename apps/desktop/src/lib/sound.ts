import { useSyncExternalStore } from 'react'

const VOLUME = 'volume'
const MUTED = 'muted'
const saved = Number(localStorage.getItem(VOLUME) ?? 1)
let state = { volume: saved >= 0 && saved <= 1 ? saved : 1, muted: localStorage.getItem(MUTED) === 'yes' }
const listeners = new Set<() => void>()

let context: AudioContext | null = null
let output: GainNode | null = null
let analyser: AnalyserNode | null = null
let plain: HTMLAudioElement | null = null

/** Ears hear loudness by ratio, so the middle of the slider should sound like half. */
const gain = () => (state.muted ? 0 : state.volume ** 2)

function apply() {
  if (output && context) output.gain.setTargetAtTime(gain(), context.currentTime, 0.015)
  else if (plain) plain.volume = gain()
}

/**
 * Sends the player's sound through a tap that the waveform reads. The volume comes after
 * the tap, so turning it down doesn't flatten the waveform. Needs a click to have happened.
 */
export function listenTo(element: HTMLAudioElement) {
  plain = element
  if (!context) {
    try {
      context = new AudioContext()
      analyser = context.createAnalyser()
      analyser.fftSize = 2048
      analyser.smoothingTimeConstant = 0.72
      output = context.createGain()
      output.gain.value = gain()
      context.createMediaElementSource(element).connect(analyser).connect(output).connect(context.destination)
    } catch {
      // Without it the song still plays, only with no waveform.
      context = output = analyser = null
      apply()
    }
  }
  void context?.resume()
}

export const tap = () => analyser

function change(next: Partial<typeof state>) {
  state = { ...state, ...next }
  localStorage.setItem(VOLUME, String(state.volume))
  localStorage.setItem(MUTED, state.muted ? 'yes' : 'no')
  apply()
  listeners.forEach((listener) => listener())
}

/** Moving the slider also turns the sound back on. */
export const setVolume = (volume: number) => change({ volume: Math.max(0, Math.min(1, volume)), muted: false })
export const toggleMuted = () => change(state.volume === 0 ? { volume: 0.5, muted: false } : { muted: !state.muted })

export function useVolume() {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, () => state)
}
