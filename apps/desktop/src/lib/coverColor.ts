export interface CoverColor {
  /** Both as in CSS's oklch(). How light it is comes from the theme, so it always shows. */
  chroma: number
  hue: number
}

const BINS = 24
const DULL = 0.04
/** How much of a cover has to be in colour before one is taken from it. */
const ENOUGH = 0.03

const linear = (value: number) => (value <= 10 ? value / 255 / 12.92 : ((value / 255 + 0.055) / 1.055) ** 2.4)

/** The colour that stands out most in a picture, from its red, green, blue and alpha bytes. Null for a grey one. */
export function mainColor(pixels: Uint8ClampedArray): CoverColor | null {
  const bins = Array.from({ length: BINS }, () => ({ weight: 0, a: 0, b: 0, count: 0 }))
  for (let at = 0; at + 3 < pixels.length; at += 4) {
    const [r, g, b] = [linear(pixels[at] ?? 0), linear(pixels[at + 1] ?? 0), linear(pixels[at + 2] ?? 0)]
    // OKLab, where equal distances look equally different.
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    const light = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s
    const red = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s
    const yellow = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s
    const chroma = Math.hypot(red, yellow)
    if (chroma < DULL || light < 0.2 || light > 0.96) continue
    const bin = bins[Math.floor(((Math.atan2(yellow, red) / (2 * Math.PI) + 1) % 1) * BINS)]
    if (!bin) continue
    bin.weight += chroma
    bin.a += red * chroma
    bin.b += yellow * chroma
    bin.count++
  }
  // A colour on the border of two bins counts in full for both.
  const near = bins.map((bin, at) => [bins.at(at - 1) ?? bin, bin, bins[(at + 1) % BINS] ?? bin])
  const total = (at: number, part: 'weight' | 'a' | 'b' | 'count') => (near[at] ?? []).reduce((sum, bin) => sum + bin[part], 0)
  const best = bins.reduce((top, _, at) => (total(at, 'weight') > total(top, 'weight') ? at : top), 0)
  if (total(best, 'count') < (pixels.length / 4) * ENOUGH) return null
  const [a, b] = [total(best, 'a') / total(best, 'weight'), total(best, 'b') / total(best, 'weight')]
  return {
    chroma: Math.round(Math.min(0.15, Math.max(0.06, Math.hypot(a, b))) * 1000) / 1000,
    hue: Math.round(((Math.atan2(b, a) * 180) / Math.PI + 360) % 360),
  }
}

const SIDE = 32

/** Reads the colour from a cover's address. */
export async function readCoverColor(address: string): Promise<CoverColor | null> {
  // The browser may hold a copy that an <img> asked for, which scripts aren't allowed to read.
  const answer = await fetch(address, { cache: 'no-store' })
  if (!answer.ok) return null
  const picture = await createImageBitmap(await answer.blob())
  const canvas = new OffscreenCanvas(SIDE, SIDE)
  const paint = canvas.getContext('2d')
  if (!paint) return null
  paint.drawImage(picture, 0, 0, SIDE, SIDE)
  picture.close()
  return mainColor(paint.getImageData(0, 0, SIDE, SIDE).data)
}
