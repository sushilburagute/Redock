/** What the equalizer does to a song, worked out without playing anything. */

/** The middle of each band, in hertz. Each is an octave above the last. */
export const BANDS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16_000] as const
/** How wide each band is. At this width, neighbours meet without a dip between them. */
export const WIDTH = 1.41
/** The most a band can be raised or lowered, in decibels. */
export const MOST = 12

export interface Equalizer {
  on: boolean
  /** Decibels for each of `BANDS`. */
  gains: readonly number[]
}

export const FLAT: readonly number[] = BANDS.map(() => 0)

export const PRESETS = [
  ['flat', 'Flat', FLAT],
  ['bass', 'More bass', [6, 5, 4, 2, 0, 0, 0, 0, 0, 0]],
  ['less-bass', 'Less bass', [-6, -5, -4, -2, 0, 0, 0, 0, 0, 0]],
  ['treble', 'More treble', [0, 0, 0, 0, 0, 0, 2, 4, 5, 6]],
  ['voices', 'Clearer voices', [-3, -3, -2, 0, 2, 4, 4, 2, 0, -1]],
  ['rock', 'Rock', [4, 3, 2, 0, -1, -1, 1, 2, 3, 4]],
  ['electronic', 'Electronic', [5, 4, 1, 0, -2, 1, 0, 1, 4, 5]],
  ['acoustic', 'Acoustic', [3, 3, 2, 1, 1, 1, 2, 2, 2, 1]],
  ['quiet', 'Quiet listening', [5, 4, 2, 0, -1, 0, 0, 1, 3, 4]],
] as const satisfies readonly (readonly [id: string, label: string, gains: readonly number[]])[]

export type Preset = (typeof PRESETS)[number][0]

/** The preset these gains came from, or null once any band was moved by hand. */
export const presetOf = (gains: readonly number[]): Preset | null =>
  PRESETS.find(([, , preset]) => preset.every((gain, band) => gain === gains[band]))?.[0] ?? null

const clamp = (gain: number) => Math.max(-MOST, Math.min(MOST, gain))

export const withBand = (gains: readonly number[], band: number, gain: number) =>
  gains.map((before, at) => (at === band ? clamp(gain) : before))

/** Reads what was kept from last time. Anything odd starts again from flat and off. */
export function parse(saved: string | null): Equalizer {
  try {
    const { on, gains } = JSON.parse(saved ?? '') as Partial<Equalizer>
    if (Array.isArray(gains) && gains.length === BANDS.length && gains.every(Number.isFinite)) {
      return { on: on === true, gains: gains.map(clamp) }
    }
  } catch {
    // Nothing was kept yet, or it was damaged.
  }
  return { on: false, gains: FLAT }
}

/** How much all the bands together change one pitch, in decibels. Follows the browser's peaking filter. */
export function response(gains: readonly number[], hertz: number, sampleRate = 48_000): number {
  const at = (2 * Math.PI * hertz) / sampleRate
  const size = (b0: number, b1: number, b2: number) =>
    (b0 + b1 * Math.cos(at) + b2 * Math.cos(2 * at)) ** 2 + (b1 * Math.sin(at) + b2 * Math.sin(2 * at)) ** 2
  return BANDS.reduce((total, middle, band) => {
    const amount = 10 ** ((gains[band] ?? 0) / 40)
    const angle = (2 * Math.PI * middle) / sampleRate
    const spread = Math.sin(angle) / (2 * WIDTH)
    const turn = -2 * Math.cos(angle)
    return total + 10 * Math.log10(
      size(1 + spread * amount, turn, 1 - spread * amount) / size(1 + spread / amount, turn, 1 - spread / amount),
    )
  }, 0)
}

/** Pitches spread evenly to the ear, from the lowest to the highest we can hear. */
export const PITCHES = Array.from({ length: 121 }, (_, step) => 20 * 1000 ** (step / 120))

/** How far to turn everything down, as a ratio, so raised bands don't distort loud songs. */
export function headroom({ on, gains }: Equalizer): number {
  if (!on) return 1
  return 10 ** (-Math.max(0, ...PITCHES.map((hertz) => response(gains, hertz))) / 20)
}
