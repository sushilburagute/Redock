import { describe, expect, test } from 'vitest'
import { place, settle, type Spring } from './motion'

const run = (frames: number, seconds: number) => {
  let spring: Spring = { at: 0, speed: 0 }
  const path = Array.from({ length: frames }, () => (spring = settle(spring, 10, seconds / frames)).at)
  return path
}

describe('settle', () => {
  test('arrives without going past', () => {
    const path = run(120, 2)
    expect(path.at(-1)).toBe(10)
    expect(Math.max(...path)).toBeLessThanOrEqual(10)
  })
  test('moves the same whatever the frame rate', () => {
    expect(run(12, 0.2).at(-1)).toBeCloseTo(run(29, 0.2).at(-1) ?? 0, 6)
  })
})

test('the middle cover faces forward, and the sides mirror each other', () => {
  expect(place(0, 300)).toBe('translate3d(0.00px,0,0.00px) rotateY(0.00deg)'.replace('rotateY(0.00', 'rotateY(0.00'))
  expect(place(2, 300)).toContain('rotateY(-62.00deg)')
  expect(place(-2, 300)).toContain('rotateY(62.00deg)')
})
