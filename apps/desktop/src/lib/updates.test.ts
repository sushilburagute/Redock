import { expect, test } from 'vitest'
import type { Job } from '../api/client'
import { inWords, putOff, releasePage, working } from './updates'

const job = (kind: string) => ({ kind }) as Job
const DAY = 86_400_000

test('an update waits for everything except listening for duplicates', () => {
  expect(working(undefined)).toBe(false)
  expect(working({ ipod: null, jobs: [] })).toBe(false)
  expect(working({ ipod: null, jobs: [job('recognize')] })).toBe(false)
  for (const kind of ['scan', 'batch', 'backup', 'restore', 'videos']) expect(working({ ipod: null, jobs: [job('recognize'), job(kind)] })).toBe(true)
})

test('Later hides one version for three days', () => {
  expect(putOff(null, '0.2.0', DAY)).toBe(false)
  expect(putOff(`0.2.0 ${DAY}`, '0.2.0', 3 * DAY)).toBe(true)
  expect(putOff(`0.2.0 ${DAY}`, '0.2.0', 5 * DAY)).toBe(false)
  expect(putOff(`0.2.0 ${DAY}`, '0.3.0', 2 * DAY)).toBe(false)
})

test('every reason is in words, even an unknown one', () => {
  expect(inWords('not_genuine')).toContain('wasn’t installed')
  expect(inWords(new Error('?'))).toContain('Releases page')
})

test('what’s new opens the page of that version', () => {
  expect(releasePage('0.2.0')).toBe('https://github.com/sushilburagute/Redock/releases/tag/v0.2.0')
  expect(releasePage(null)).toBe('https://github.com/sushilburagute/Redock/releases')
})
