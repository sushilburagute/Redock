import { expect, test } from 'vitest'
import { mainColor } from './coverColor'

const picture = (...parts: [count: number, r: number, g: number, b: number][]) =>
  new Uint8ClampedArray(parts.flatMap(([count, ...color]) => Array.from({ length: count }, () => [...color, 255]).flat()))

test('the strongest colour wins over a large dull background', () => {
  const color = mainColor(picture([900, 30, 30, 32], [100, 220, 40, 40]))
  expect(color?.hue).toBeGreaterThan(15)
  expect(color?.hue).toBeLessThan(40)
})

test('a grey cover, or one with only a speck of colour, has none', () => {
  expect(mainColor(picture([500, 20, 20, 20], [500, 230, 230, 230]))).toBeNull()
  expect(mainColor(picture([990, 128, 128, 128], [10, 255, 0, 0]))).toBeNull()
})

test('a very bright colour is calmed down', () => {
  expect(mainColor(picture([100, 255, 0, 255]))?.chroma).toBe(0.15)
})
