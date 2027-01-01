import { expect, test } from 'vitest'
import { limit } from './limit'

test('a few at a time, newest first, and never the unwanted', async () => {
  const run = limit(1)
  const order: string[] = []
  let finish: () => void = () => undefined
  const on = new AbortController()
  const off = new AbortController()
  const job = (name: string) => () => { order.push(name); return Promise.resolve(name) }
  const first = run(() => new Promise<undefined>((resolve) => { order.push('first'); finish = () => resolve(undefined) }), on.signal)
  const second = run(job('second'), on.signal)
  const unwanted = run(job('unwanted'), off.signal)
  const newest = run(job('newest'), on.signal)
  off.abort()
  await expect(unwanted).rejects.toBeDefined()
  finish()
  await Promise.all([first, second, newest])
  expect(order).toEqual(['first', 'newest', 'second'])
})
