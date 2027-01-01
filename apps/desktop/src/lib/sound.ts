import { useSyncExternalStore } from 'react'
import { BANDS, headroom, parse, WIDTH, type Equalizer } from './equalizer'

const VOLUME = 'volume'
const MUTED = 'muted'
const EQUALIZER = 'equalizer'
const saved = Number(localStorage.getItem(VOLUME) ?? 1)
let state = { volume: saved >= 0 && saved <= 1 ? saved : 1, muted: localStorage.getItem(MUTED) === 'yes' }
let equalizer = parse(localStorage.getItem(EQUALIZER))
const listeners = new Set<() => void>()

let context: AudioContext | null = null
let output: GainNode | null = null
let analyser: AnalyserNode | null = null
let filters: BiquadFilterNode[] = []
let plain: HTMLAudioElement | null = null

/** Ears hear loudness by ratio, so the middle of the slider should sound like half. */
const gain = () => (state.muted ? 0 : state.volume ** 2)

/** Changes glide over a few hundredths of a second, so they don't click. */
const glide = (to: AudioParam, value: number, { currentTime }: AudioContext) => to.setTargetAtTime(value, currentTime, 0.015)

function apply() {
  if (output && context) {
    const { on, gains } = equalizer
    for (const [band, filter] of filters.entries()) glide(filter.gain, on ? gains[band] ?? 0 : 0, context)
    glide(output.gain, gain() * headroom(equalizer), context)
  } else if (plain) plain.volume = gain()
}

/**
 * Sends the player's sound through the equalizer, then a tap that the waveform reads. The
 * volume comes after the tap, so turning it down doesn't flatten the waveform. Needs a click
 * to have happened.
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
      output.gain.value = gain() * headroom(equalizer)
      filters = BANDS.map((hertz, band) => new BiquadFilterNode(context as AudioContext, {
        type: 'peaking', frequency: hertz, Q: WIDTH, gain: equalizer.on ? equalizer.gains[band] : 0,
      }))
      const source: AudioNode = context.createMediaElementSource(element)
      filters.reduce((from, filter) => from.connect(filter), source).connect(analyser).connect(output).connect(context.destination)
    } catch {
      // Without it the song still plays, only with no waveform or equalizer.
      context = output = analyser = null
      filters = []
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

export function setEqualizer(next: Partial<Equalizer>) {
  equalizer = { ...equalizer, ...next }
  localStorage.setItem(EQUALIZER, JSON.stringify(equalizer))
  apply()
  listeners.forEach((listener) => listener())
}

function listen(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export const useVolume = () => useSyncExternalStore(listen, () => state)
export const useEqualizer = () => useSyncExternalStore(listen, () => equalizer)
