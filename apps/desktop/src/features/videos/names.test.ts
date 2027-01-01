import { expect, test } from 'vitest'
import { subtitleOf } from './names'

test('an episode says where it belongs, and leaves out what isn’t known', () => {
  const episode = { kind: 'tv_show', show: 'Signal Hill', season: 1, episode: 2, artist: '' } as const
  expect(subtitleOf(episode)).toBe('Signal Hill, season 1, episode 2')
  expect(subtitleOf({ ...episode, show: '', season: 0 })).toBe('No show, episode 2')
  expect(subtitleOf({ ...episode, kind: 'music_video' })).toBe('No artist')
  expect(subtitleOf({ ...episode, kind: 'movie' })).toBe('')
})
