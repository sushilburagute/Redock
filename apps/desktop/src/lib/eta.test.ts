import { expect, test } from 'vitest'
import { secondsLeft, timeLeft } from './eta'

test('time left follows the speed so far', () => {
  expect(secondsLeft({ done: 20, total: 80, since: 100 }, 160)).toBe(180)
  expect(timeLeft(180)).toBe('About 3 min left')
  expect(timeLeft(20)).toBe('Less than a minute left')
  expect(timeLeft(4000)).toBe('About 1 h 7 min left')
})

test('nothing is said before there is something to go on', () => {
  expect(secondsLeft({ done: 0, total: 80, since: 100 }, 160)).toBeNull()
  expect(secondsLeft({ done: 1, total: 80, since: 100 }, 102)).toBeNull()
  expect(secondsLeft({ done: 80, total: 80, since: 100 }, 160)).toBeNull()
  expect(timeLeft(null)).toBe('')
})
