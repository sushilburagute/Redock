import { useState } from 'react'
import type { Playlist, Song } from '../../api/client'
import { usePlaylistActions } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { usePlayer } from '../../components/playerContext'
import { length, songs as songCount } from '../../lib/format'

/** Spotify songs that need a yes or no, then the ones the owner simply doesn't have. */
export function ToCheck({ playlist, songs }: { playlist: Playlist; songs: Map<string, Song> }) {
  const { answer } = usePlaylistActions()
  const player = usePlayer()
  const [showMissing, setShowMissing] = useState(false)
  const [copied, setCopied] = useState(false)
  const unsure = playlist.unmatched.filter((song) => song.closest_song_id)
  const missing = playlist.unmatched.filter((song) => !song.closest_song_id)
  const copy = () => {
    void navigator.clipboard.writeText(missing.map((song) => `${song.artist} - ${song.title}`).join('\n')).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    })
  }
  return (
    <div className="scroll-area max-h-[45%] shrink-0 border-b border-line-subtle bg-surface-2 px-4 py-3">
      {unsure.length > 0 && (
        <>
          <h2 className="type-section text-fg">Is this the same song?</h2>
          <ul className="mt-1">
            {unsure.map((song) => {
              const closest = songs.get(song.closest_song_id ?? '')
              return (
                <li key={song.uri} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] items-center gap-x-5 border-t border-line-subtle py-2 first:border-0">
                  <Side label="On Spotify" title={song.title} detail={[song.artist, song.duration_ms > 0 && length(song.duration_ms)].filter(Boolean).join(', ')} />
                  {closest ? <Side label="In your library" title={closest.title} detail={`${closest.artist}, ${length(closest.duration_ms)}`} /> : <span className="text-fg-tertiary">Your copy is gone</span>}
                  <span className="flex gap-2">
                    {closest && <Button variant="secondary" aria-label={`Play ${closest.title}`} onClick={() => player.play(closest)}>Play</Button>}
                    <Button variant="secondary" disabled={answer.isPending} onClick={() => answer.mutate({ id: playlist.id, uri: song.uri, songId: null })}>No</Button>
                    <Button variant="secondary" disabled={!closest || answer.isPending} onClick={() => answer.mutate({ id: playlist.id, uri: song.uri, songId: song.closest_song_id })}>Yes, add it</Button>
                  </span>
                </li>
              )
            })}
          </ul>
          {answer.error && <p role="alert" className="mt-2 text-danger">{answer.error.message}</p>}
        </>
      )}
      {missing.length > 0 && (
        <div className={unsure.length ? 'mt-3 border-t border-line-subtle pt-3' : ''}>
          <div className="flex items-center gap-2">
            <p className="mr-auto type-body">{songCount(missing.length)} on Spotify that you don’t have</p>
            <Button variant="secondary" aria-expanded={showMissing} onClick={() => setShowMissing(!showMissing)}>{showMissing ? 'Hide' : 'Show'}</Button>
            <Button variant="secondary" onClick={copy}>{copied ? 'Copied' : 'Copy list'}</Button>
          </div>
          {showMissing && <ul className="mt-2 select-text">{missing.map((song) => <li key={song.uri} className="truncate">{song.title} <span className="text-fg-tertiary">by {song.artist}</span></li>)}</ul>}
        </div>
      )}
    </div>
  )
}

function Side({ label, title, detail }: { label: string; title: string; detail: string }) {
  return (
    <span className="min-w-0">
      <span className="sr-only">{label}: </span>
      <span className="block truncate type-ui text-fg" title={title}>{title}</span>
      <span className="block truncate type-meta text-fg-tertiary">{label === 'On Spotify' ? 'Spotify: ' : 'Yours: '}{detail}</span>
    </span>
  )
}
