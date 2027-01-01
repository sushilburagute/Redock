import type { Song } from '../api/client'

const LOSSLESS = new Set(['flac'])

/**
 * Which copy to suggest keeping: complete tags first, then quality, then the one that sits
 * in a real album. It is only a suggestion, so the reason is shown with it.
 */
export function suggestKeep(songs: Song[]): { song: Song; reason: string } | null {
  const measures: [(song: Song) => number, string][] = [
    [(song) => -song.missing.length, 'its tags are more complete'],
    [(song) => (LOSSLESS.has(song.format) ? 10_000 : song.bitrate_kbps), 'it has the higher quality'],
    [(song) => (song.track_number > 0 ? 1 : 0), 'it’s part of an album'],
    [(song) => song.plays, 'you’ve played it more'],
  ]
  const [first] = songs
  if (!first) return null
  for (const [measure, reason] of measures) {
    const best = Math.max(...songs.map(measure))
    const winners = songs.filter((song) => measure(song) === best)
    if (winners.length < songs.length && winners[0]) return { song: winners[0], reason }
  }
  return { song: first, reason: 'the copies are equally good' }
}
