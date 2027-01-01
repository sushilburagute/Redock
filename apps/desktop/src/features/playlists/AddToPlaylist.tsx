import { CaretDown, Playlist as PlaylistIcon, Plus } from '@phosphor-icons/react'
import { useState } from 'react'
import type { Playlist, Song } from '../../api/client'
import { usePlaylistActions, usePlaylists } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '../../components/ui/menu'
import { songs as songCount } from '../../lib/format'
import { say } from '../../lib/toast'
import { NameDialog } from './NameDialog'

/** Adds the chosen songs to the end of a playlist, or starts one with them. */
export function AddToPlaylist({ songs }: { songs: Song[] }) {
  const playlists = usePlaylists().data ?? []
  const { save } = usePlaylistActions()
  const [naming, setNaming] = useState(false)
  const ids = songs.map((song) => song.id)
  const done = (name: string) => say(`Added ${songCount(songs.length)} to ${name}`)
  const add = (playlist: Playlist) =>
    save.mutate({ id: playlist.id, name: playlist.name, songIds: [...playlist.songs.map((song) => song.song_id), ...ids] }, { onSuccess: () => done(playlist.name), onError: (error) => say(error.message, true) })
  return (
    <>
      <Menu>
        <MenuTrigger asChild>
          <Button variant="secondary" aria-label="Add the chosen songs to a playlist" disabled={!songs.length || save.isPending}>
            Add to playlist<CaretDown weight="bold" size={12} className="text-fg-tertiary" />
          </Button>
        </MenuTrigger>
        {/* The name dialog takes the focus instead of the button. */}
        <MenuContent align="end" onCloseAutoFocus={(event) => { if (naming) event.preventDefault() }}>
          <MenuItem onSelect={() => setNaming(true)}><Plus className="shrink-0 text-fg-tertiary" />New playlist…</MenuItem>
          {playlists.length > 0 && <MenuSeparator />}
          {playlists.map((playlist) => (
            <MenuItem key={playlist.id} onSelect={() => add(playlist)}>
              <PlaylistIcon className="shrink-0 text-fg-tertiary" /><span className="truncate">{playlist.name}</span>
            </MenuItem>
          ))}
        </MenuContent>
      </Menu>
      {naming && (
        <NameDialog title={`New playlist with ${songCount(songs.length)}`} action="Make playlist" error={save.error} onClose={() => setNaming(false)}
          onSave={(name) => save.mutate({ id: null, name, songIds: ids }, { onSuccess: () => { setNaming(false); done(name) } })} />
      )}
    </>
  )
}
