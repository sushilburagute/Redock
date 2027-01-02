import { expect, test } from 'vitest'
import type { Song } from '../api/client'
import { forgotten, genres, genresByDecade, growth, hours, lastPlayedByMonth, lengths, listenedMs, mainGenres, playsByDecade, qualities, topArtists } from './stats'

const song = (part: Partial<Song>): Song => ({
  id: 'm1', in_library: true, on_ipod: true, title: 'T', artist: 'A', album: 'B', album_artist: '', composer: '', genre: '', year: 0,
  track_number: 0, disc_number: 0, compilation: false, duration_ms: 60_000, bitrate_kbps: 0, size: 0, format: 'mp3', kind: 'music',
  plays: 0, rating: 0, last_played: 0, skips: 0, added: 0, has_artwork: false, cover: '', path: '', problem: null, missing: [], ...part,
})
const now = new Date(2027, 0, 15)
const at = (...date: [number, number, number]) => new Date(...date).getTime() / 1000

test('listening time counts every play', () => {
  expect(hours(listenedMs([song({ plays: 90 }), song({ plays: 30 })]))).toBe('2 hours')
  expect(hours(listenedMs([song({ plays: 3 })]))).toBe('3 min')
})

test('spellings of one name are counted together, and unplayed names are left out', () => {
  expect(genres([song({ genre: 'Rock', plays: 2 }), song({ genre: 'rock', plays: 3 }), song({ genre: 'Pop' })], 'plays')).toEqual([{ key: 'rock', name: 'Rock', value: 5 }])
  expect(topArtists([song({ plays: 1 }), song({ artist: 'C', plays: 4 })], 5).map((artist) => artist.name)).toEqual(['C', 'A'])
})

test('a collection counts for whoever sings, not for Various Artists', () => {
  const shared = song({ artist: 'Asha, Kishore', album_artist: 'Various Artists', plays: 2 })
  expect(topArtists([shared], 5)).toEqual([{ key: 'asha', name: 'Asha', value: 2 }])
})

test('months run up to this one, across a new year', () => {
  const months = lastPlayedByMonth([song({ last_played: at(2027, 0, 2) }), song({ last_played: at(2026, 11, 31) }), song({ last_played: at(2025, 11, 31) })], now)
  expect(months).toHaveLength(12)
  expect(months.slice(-2).map((month) => month.value)).toEqual([1, 1])
  expect(months.reduce((sum, month) => sum + month.value, 0)).toBe(2)
})

test('decades have no gaps', () => {
  expect(playsByDecade([song({ year: 1985, plays: 1 }), song({ year: 2004, plays: 2 }), song({ plays: 9 })]).map((decade) => decade.value)).toEqual([1, 0, 2])
  expect(playsByDecade([])).toEqual([])
})

test('a forgotten song was played often, but not lately', () => {
  const old = song({ id: 'm2', plays: 20, last_played: at(2026, 0, 1) })
  expect(forgotten([old, song({ plays: 20, last_played: at(2027, 0, 1) }), song({ plays: 1, last_played: 1 })], 5, now.getTime())).toEqual([old])
})

test('genres are counted in each decade, with the smaller ones together at the end', () => {
  const songs = [song({ year: 1985, genre: 'Rock' }), song({ year: 2004, genre: 'rock' }), song({ year: 2005, genre: 'Ska' }), song({ genre: 'Rock' })]
  expect(genresByDecade(songs, ['rock']).map((decade) => decade.values)).toEqual([[1, 0], [0, 0], [1, 1]])
  expect(genresByDecade([song({ year: 1999 })], ['no genre'])[0]?.values).toEqual([1, 0])
})

test('a genre matters for its plays as well as its songs', () => {
  const songs = [song({ genre: 'Pop' }), song({ genre: 'Pop' }), song({ genre: 'Ska' }), song({ genre: 'Jazz', plays: 9 })]
  expect(mainGenres(songs, 2).map((genre) => genre.name)).toEqual(['Jazz', 'Pop'])
})

test('a library grows day by day at first, and by months once it’s older', () => {
  const young = growth([song({ added: at(2027, 0, 13) }), song({ added: at(2027, 0, 15) })], now)
  expect(young.map((day) => day.value)).toEqual([0, 1, 1, 2])
  const old = growth([song({ added: at(2026, 9, 31) }), song({ added: at(2026, 11, 1) })], now)
  expect(old.map((month) => month.value)).toEqual([0, 1, 1, 2, 2])
  expect(growth([song({})], now)).toEqual([])
})

test('a very old library still starts with what it already had', () => {
  const months = growth([song({ added: at(2015, 0, 1) })], now)
  expect(months).toHaveLength(37)
  expect(months[0]?.value).toBe(1)
})

test('every song has one length and one quality', () => {
  const songs = [song({ duration_ms: 60_000, bitrate_kbps: 320 }), song({ duration_ms: 120_000, bitrate_kbps: 128 }), song({ duration_ms: 900_000, bitrate_kbps: 900 })]
  expect(lengths(songs).map((group) => group.value)).toEqual([1, 1, 0, 0, 0, 1])
  expect(qualities(songs).map((group) => group.value)).toEqual([2, 0, 0, 0, 1])
})
