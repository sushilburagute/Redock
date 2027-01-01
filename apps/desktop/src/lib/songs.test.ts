import { describe, expect, it } from 'vitest'
import type { Song } from '../api/client'
import { litContacts } from './dock'
import { ago, length } from './format'
import { suggestKeep } from './keep'
import { filterSongs, groupAlbums, groupArtists, sortSongs } from './songs'

const song = (over: Partial<Song>): Song => ({
  id: 'm1', in_library: true, on_ipod: true, title: 'Title', artist: 'Artist', album: 'Album',
  album_artist: '', composer: '', genre: '', year: 0, track_number: 0, disc_number: 0,
  compilation: false, duration_ms: 0, bitrate_kbps: 0, size: 0, format: 'mp3', kind: 'music',
  plays: 0, last_played: 0, skips: 0, added: 0, rating: 0, has_artwork: true, cover: '', path: '', problem: null, missing: [], ...over,
})

describe('filterSongs', () => {
  const all = [
    song({ id: 'm1', title: 'Halo', artist: 'Beyoncé' }),
    song({ id: 'm2', title: 'दिल से', artist: 'A. R. Rahman', missing: ['artwork'] }),
    song({ id: 'i3', title: 'Halo', artist: 'Someone', in_library: false, missing: ['genre'] }),
  ]
  it('finds every word, without caring about accents', () => {
    expect(filterSongs(all, 'beyonce halo', 'all').map((s) => s.id)).toEqual(['m1'])
    expect(filterSongs(all, 'दिल', 'all').map((s) => s.id)).toEqual(['m2'])
    expect(filterSongs(all, 'दल', 'all')).toEqual([])
  })
  it('combines the search with what to show', () => {
    expect(filterSongs(all, 'halo', 'only_ipod').map((s) => s.id)).toEqual(['i3'])
    expect(filterSongs(all, '', 'missing_tags').map((s) => s.id)).toEqual(['i3'])
    expect(filterSongs(all, '', 'missing_artwork').map((s) => s.id)).toEqual(['m2'])
  })
})

describe('grouping', () => {
  it('keeps two artists’ albums of one name apart, and unnamed ones last', () => {
    const albums = groupAlbums([
      song({ album: '' }),
      song({ album: 'Hits', album_artist: 'B' }),
      song({ album: 'Hits', album_artist: 'A' }),
      song({ album: 'hits', album_artist: 'a' }),
    ])
    expect(albums.map((a) => [a.name, a.detail, a.songs.length])).toEqual([
      ['Hits', 'A', 2], ['Hits', 'B', 1], ['', 'Artist', 1],
    ])
  })
  it('files a soundtrack under its album artist', () => {
    const artists = groupArtists([song({ artist: 'X', album_artist: 'Various' }), song({ artist: 'Y', album_artist: 'Various' })])
    expect(artists.map((a) => a.name)).toEqual(['Various'])
  })
})

it('sorts discs and tracks in order', () => {
  const sorted = sortSongs(
    [song({ id: 'c', disc_number: 2, track_number: 1 }), song({ id: 'b', disc_number: 1, track_number: 10 }), song({ id: 'a', disc_number: 1, track_number: 2 })],
    { key: 'album', down: false },
  )
  expect(sorted.map((s) => s.id)).toEqual(['a', 'b', 'c'])
})

it('never lights all 30 contacts while one song is missing', () => {
  expect(litContacts(1533, 1534)).toBe(29)
  expect(litContacts(1534, 1534)).toBe(30)
  expect(litContacts(1, 5000)).toBe(1)
  expect(litContacts(0, 5000)).toBe(0)
  expect(litContacts(0, 0)).toBe(0)
})

it('writes lengths and times the way a person would', () => {
  expect(length(185_000)).toBe('3:05')
  expect(length(3_725_000)).toBe('1:02:05')
  expect(ago(1000, 1_030_000)).toBe('just now')
  expect(ago(1000, 1_400_000)).toBe('6 minutes ago')
})

it('suggests the better copy and says why', () => {
  const plain = song({ id: 'a', bitrate_kbps: 320, track_number: 1 })
  expect(suggestKeep([song({ id: 'b', bitrate_kbps: 320, missing: ['genre'] }), plain])).toEqual({ song: plain, reason: 'its tags are more complete' })
  expect(suggestKeep([song({ id: 'b', bitrate_kbps: 128 }), plain])?.reason).toBe('it has the higher quality')
  expect(suggestKeep([song({ id: 'b', bitrate_kbps: 320 }), plain])?.reason).toBe('it’s part of an album')
  expect(suggestKeep([plain, song({ ...plain, id: 'c' })])?.song.id).toBe('a')
})
