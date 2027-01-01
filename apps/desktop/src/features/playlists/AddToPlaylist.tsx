import { useState } from 'react'
import type { Song } from '../../api/client'
import { usePlaylistActions, usePlaylists } from '../../api/queries'
import { songs as songCount } from '../../lib/format'
import { NameDialog } from './PlaylistsPage'

/** Adds the chosen songs to the end of a playlist, or starts one with them. */
export function AddToPlaylist({ songs }: { songs: Song[] }) {
  const playlists = usePlaylists().data ?? []
  const { save } = usePlaylistActions()
  const [naming, setNaming] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  const ids = songs.map((song) => song.id)
  const done = (name: string) => {
    setNote(`Added ${songCount(songs.length)} to ${name}`)
    setTimeout(() => setNote(null), 3000)
  }
  const choose = (value: string) => {
    if (value === 'new') return setNaming(true)
    const playlist = playlists.find((item) => item.id === value)
    if (playlist) {
      save.mutate({ id: playlist.id, name: playlist.name, songIds: [...playlist.songs.map((song) => song.song_id), ...ids] }, { onSuccess: () => done(playlist.name) })
    }
  }
  return (
    <>
      <span role="status" className="text-sm text-ink-soft">{save.error && !naming ? save.error.message : note}</span>
      <select aria-label="Add the chosen songs to a playlist" value="" disabled={!songs.length || save.isPending} onChange={(event) => choose(event.target.value)} className="w-40 rounded-md border border-edge bg-face px-2.5 py-1.5 disabled:opacity-50">
        <option value="" disabled>Add to playlist</option>
        <option value="new">New playlist…</option>
        {playlists.map((playlist) => <option key={playlist.id} value={playlist.id}>{playlist.name}</option>)}
      </select>
      {naming && (
        <NameDialog title={`New playlist with ${songCount(songs.length)}`} action="Make playlist" error={save.error} onClose={() => setNaming(false)}
          onSave={(name) => save.mutate({ id: null, name, songIds: ids }, { onSuccess: () => { setNaming(false); done(name) } })} />
      )}
    </>
  )
}
