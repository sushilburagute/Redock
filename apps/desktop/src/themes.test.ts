import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { ACCENTS, THEMES } from './lib/looks'

const css = readFileSync(new URL('./themes.css', import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '')
const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selectors = '', body = '']) => ({
  selectors: selectors.split(',').map((one) => one.trim()),
  values: Object.fromEntries([...body.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map(([, name = '', value = '']) => [name, value.trim()])),
}))

type Side = 'dark' | 'light'
/** What a theme and an accent come to, with rules applied as the browser would: the more exact ones last. */
function look(side: Side, theme: string, accent: string): Record<string, string> {
  const order = [':root', `.${side}`, `.${side}[data-theme='${theme}']`, `[data-accent].${side}`, `[data-accent='${accent}'][class]`]
  const used = accent === 'theme' ? order.slice(0, 3) : order
  return Object.assign({}, ...used.flatMap((selector) => rules.filter((rule) => rule.selectors.includes(selector)).map((rule) => rule.values))) as Record<string, string>
}

type Triple = [number, number, number]
const linear = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
const NAMED: Record<string, string> = { white: '#ffffff', black: '#000000' }
function rgb(color = ''): Triple {
  const hex = NAMED[color] ?? color
  if (!/^#[0-9a-f]{6}$/.test(hex)) throw new Error(`Not a colour: ${color}`)
  return [1, 3, 5].map((at) => linear(parseInt(hex.slice(at, at + 2), 16) / 255)) as Triple
}
const luminance = ([r, g, b]: Triple) => 0.2126 * r + 0.7152 * g + 0.0722 * b
function contrast(a: Triple, b: Triple): number {
  const [low = 0, high = 0] = [luminance(a), luminance(b)].sort((x, y) => x - y)
  return (high + 0.05) / (low + 0.05)
}
function oklab([r, g, b]: Triple): Triple {
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s]
}
function fromOklab([L, a, b]: Triple): Triple {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
  const clip = (value: number) => Math.max(0, Math.min(1, value))
  return [clip(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s), clip(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s), clip(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s)]
}
/** CSS's `color-mix(in oklab, one, two share)`. */
const mixed = (one: Triple, two: Triple, share: number) => fromOklab(oklab(one).map((value, at) => value * (1 - share) + (oklab(two)[at] ?? 0) * share) as Triple)
const part = (value = '') => parseFloat(value) / 100

const sides = ['dark', 'light'] as const
const themes = THEMES.map(([id]) => id).flatMap((theme) => sides.map((side) => ({ theme, side })))
const looks = themes.flatMap((one) => ACCENTS.map(([accent]) => ({ ...one, accent })))

test.each(themes)('words read well in $theme, $side', ({ theme, side }) => {
  const now = look(side, theme, 'theme')
  for (const surface of ['--bg-canvas', '--bg-surface-1', '--bg-surface-2']) {
    for (const ink of ['--text-primary', '--text-secondary', '--text-tertiary', '--text-quaternary', '--status-success', '--status-warning', '--status-danger', '--status-info']) {
      expect(contrast(rgb(now[ink]), rgb(now[surface])), `${ink} on ${surface}`).toBeGreaterThanOrEqual(4.5)
    }
  }
})

test.each(themes)('words read well over any cover’s colour in $theme, $side', ({ theme, side }) => {
  const now = look(side, theme, 'theme')
  for (let hue = 0; hue < 360; hue += 15) {
    const turn = (hue * Math.PI) / 180
    const cover = fromOklab([Number(now['--cover-lightness']), 0.15 * Math.cos(turn), 0.15 * Math.sin(turn)])
    const wash = mixed(rgb(now['--bg-surface-1']), cover, part(now['--cover-wash']))
    expect(contrast(rgb(now['--text-tertiary']), wash), `hue ${hue}`).toBeGreaterThanOrEqual(4.5)
    expect(contrast(cover, rgb(now['--bg-surface-1'])), `the colour itself, hue ${hue}`).toBeGreaterThanOrEqual(3)
  }
})

test.each(looks)('the $accent accent works in $theme, $side', ({ theme, side, accent }) => {
  const now = look(side, theme, accent)
  const fill = rgb(now['--accent'])
  const ink = rgb(now['--accent-foreground'])
  expect(contrast(ink, fill), 'words on a button').toBeGreaterThanOrEqual(4.5)
  expect(contrast(ink, mixed(fill, rgb(now['--accent-toward']), 0.12)), 'words on a button pointed at').toBeGreaterThanOrEqual(4.5)
  expect(contrast(fill, rgb(now['--bg-surface-1'])), 'a button on a pane').toBeGreaterThanOrEqual(3)
  const strong = mixed(fill, rgb(now['--accent-away']), part(now['--accent-lift']))
  for (const surface of ['--bg-surface-1', '--bg-surface-2']) expect(contrast(strong, rgb(now[surface])), `accent words on ${surface}`).toBeGreaterThanOrEqual(4.5)
})
