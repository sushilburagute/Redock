import { expect, test } from 'vitest'
import { BANDS, FLAT, headroom, MOST, parse, PITCHES, PRESETS, presetOf, response, withBand } from './equalizer'

test('flat changes nothing at any pitch', () => {
  for (const hertz of PITCHES) expect(response(FLAT, hertz)).toBeCloseTo(0)
  expect(headroom({ on: true, gains: FLAT })).toBeCloseTo(1)
})

test('one band changes its own pitch by what was asked, and far ones hardly at all', () => {
  const gains = withBand(FLAT, 5, 6)
  expect(response(gains, 1000)).toBeCloseTo(6)
  expect(response(gains, 62)).toBeLessThan(0.1)
  expect(response(gains, 16_000)).toBeLessThan(0.1)
})

test('no mix of bands can make a song louder than it was', () => {
  const everything = BANDS.map(() => MOST)
  for (const gains of [everything, ...PRESETS.map(([, , preset]) => preset)]) {
    const down = 20 * Math.log10(headroom({ on: true, gains }))
    for (const hertz of PITCHES) expect(response(gains, hertz) + down).toBeLessThanOrEqual(1e-9)
  }
  expect(headroom({ on: false, gains: everything })).toBe(1)
  expect(headroom({ on: true, gains: BANDS.map(() => -6) })).toBe(1)
})

test('moving a band leaves its preset, and can’t go past the ends', () => {
  for (const [id, , gains] of PRESETS) expect(presetOf(gains)).toBe(id)
  expect(presetOf(withBand(FLAT, 0, 1))).toBeNull()
  expect(withBand(FLAT, 9, 40)[9]).toBe(MOST)
})

test('what was kept comes back, and anything damaged starts flat and off', () => {
  const kept = { on: true, gains: withBand(FLAT, 2, -3.5) }
  expect(parse(JSON.stringify(kept))).toEqual(kept)
  for (const bad of [null, '', '{', 'null', '{"on":true,"gains":[1]}', '{"on":true,"gains":[null,0,0,0,0,0,0,0,0,0]}']) {
    expect(parse(bad)).toEqual({ on: false, gains: FLAT })
  }
})
