import { ArrowBendDownRight, CopySimple, DotsThreeVertical, PencilSimple, Play, Playlist as PlaylistIcon, Plus, Queue, Shuffle, Trash, User, VinylRecord } from '@phosphor-icons/react'
import { DropdownMenu } from 'radix-ui'
import { useCallback, useState, type ReactNode } from 'react'
import { useBatchActions, usePlaylistActions, usePlaylists } from '../api/queries'
import { TagEditor } from '../features/changes/TagEditor'
import { NameDialog } from '../features/playlists/NameDialog'
import { songs as songCount } from '../lib/format'
import { atOnce } from '../lib/input'
import { showAlbum, showArtist } from '../lib/libraryView'
import { review } from '../lib/review'
import { shuffled } from '../lib/songs'
import { say } from '../lib/toast'
import { usePlayer } from './playerContext'
import { SongMenuContext, useSongMenu, type MenuFor } from './songMenuContext'
import { Button } from './ui/button'
import { MENU, MENU_ITEM, MENU_ORIGIN, Menu, MenuContent, MenuItem, MenuSeparator } from './ui/menu'

const ICON = 'shrink-0 text-fg-tertiary'

/** One menu for every song, album and artist, opened by its button or a right click. */
export function SongMenuProvider({ children }: { children: ReactNode }) {
  const [what, setWhat] = useState<MenuFor & { x: number; y: number }>()
  const [open, setOpen] = useState(false)
  const [doing, setDoing] = useState<'edit' | 'name' | null>(null)
  const player = usePlayer()
  const playlists = usePlaylists().data ?? []
  const { save } = usePlaylistActions()
  const show = useCallback((next: MenuFor, { clientX: x, clientY: y }: { clientX: number; clientY: number }) => {
    setWhat({ ...next, x, y })
    setOpen(true)
  }, [])

  const songs = what?.songs ?? []
  const first = songs[0]
  const many = songs.length > 1 || what?.name !== undefined
  const playable = songs.filter((song) => song.in_library && !song.problem)
  const owned = songs.filter((song) => song.in_library)
  const { removeSongs } = useBatchActions()
  const editable = songs.filter((song) => !song.problem)
  const ids = songs.map((song) => song.id)
  const added = (to: string) => say(`Added ${songCount(songs.length)} to ${to}`)
  const sameAlbum = first && songs.every((song) => song.album === first.album)
  const wrong = (error: Error) => say(error.message, true)

  return (
    <SongMenuContext.Provider value={show}>
      {children}
      <Menu open={open} onOpenChange={setOpen}>
        <DropdownMenu.Trigger asChild><span aria-hidden className="pointer-events-none fixed size-0" style={{ left: what?.x, top: what?.y }} /></DropdownMenu.Trigger>
        <MenuContent align="start" className="min-w-52" aria-label={what?.name ?? first?.title} onCloseAutoFocus={(event) => { if (doing) event.preventDefault() }}>
          <MenuItem disabled={!playable.length} onSelect={() => { const one = playable[0]; if (one) player.play(one, many ? playable : what?.from) }}><Play className={ICON} />Play</MenuItem>
          {many && <MenuItem disabled={!playable.length} onSelect={() => { const mixed = shuffled(playable); if (mixed[0]) player.play(mixed[0], mixed) }}><Shuffle className={ICON} />Shuffle</MenuItem>}
          <MenuItem disabled={!playable.length} onSelect={() => { player.queue(playable, 'next'); say(playable.length === 1 ? 'Plays next' : `${songCount(playable.length)} play next`) }}><ArrowBendDownRight className={ICON} />Play next</MenuItem>
          <MenuItem disabled={!playable.length} onSelect={() => { player.queue(playable, 'last'); added('the queue') }}><Queue className={ICON} />Add to queue</MenuItem>
          <MenuSeparator />
          <DropdownMenu.Sub>
            <DropdownMenu.SubTrigger className={`${MENU_ITEM} data-[state=open]:bg-surface-3`}><Plus className={ICON} />Add to playlist<span aria-hidden className="ml-auto pl-4 text-fg-tertiary">›</span></DropdownMenu.SubTrigger>
            <DropdownMenu.Portal>
              <DropdownMenu.SubContent sideOffset={4} collisionPadding={8} ref={atOnce} className={`${MENU} ${MENU_ORIGIN} max-w-72 min-w-44`}>
                <MenuItem onSelect={() => setDoing('name')}><Plus className={ICON} />New playlist…</MenuItem>
                {playlists.length > 0 && <MenuSeparator />}
                {playlists.map((playlist) => (
                  <MenuItem key={playlist.id} onSelect={() => save.mutate({ id: playlist.id, name: playlist.name, songIds: [...playlist.songs.map((song) => song.song_id), ...ids] }, { onSuccess: () => added(playlist.name), onError: wrong })}>
                    <PlaylistIcon className={ICON} /><span className="truncate">{playlist.name}</span>
                  </MenuItem>
                ))}
              </DropdownMenu.SubContent>
            </DropdownMenu.Portal>
          </DropdownMenu.Sub>
          <MenuItem disabled={!editable.length} onSelect={() => setDoing('edit')}><PencilSimple className={ICON} />{many ? `Edit tags of ${songCount(editable.length)}` : 'Edit tags'}</MenuItem>
          <MenuSeparator />
          {first && sameAlbum && first.album && <MenuItem onSelect={() => showAlbum(first)}><VinylRecord className={ICON} />Go to album</MenuItem>}
          {first && <MenuItem onSelect={() => showArtist(first)}><User className={ICON} />Go to artist</MenuItem>}
          <MenuItem onSelect={() => { void navigator.clipboard.writeText(many ? (what?.name ?? '') : `${first?.title} by ${first?.artist}`).then(() => say('Copied')) }}><CopySimple className={ICON} />{many ? 'Copy name' : 'Copy title and artist'}</MenuItem>
          <MenuSeparator />
          <MenuItem disabled={!owned.length} onSelect={() => removeSongs.mutate({ title: `Remove ${many ? (songs.length === owned.length && what?.name ? `“${what.name}”` : songCount(owned.length)) : `“${first?.title || 'one song'}”`}`, songIds: owned.map((song) => song.id) }, { onSuccess: (batch) => review(batch.id), onError: wrong })} className="text-danger data-highlighted:text-danger"><Trash className="shrink-0" />Remove from library…</MenuItem>
        </MenuContent>
      </Menu>
      {doing === 'edit' && <TagEditor songs={editable} onClose={() => setDoing(null)} />}
      {doing === 'name' && (
        <NameDialog title={`New playlist with ${songCount(songs.length)}`} action="Make playlist" start={many ? (what?.name ?? '') : ''} error={save.error} onClose={() => setDoing(null)}
          onSave={(name) => save.mutate({ id: null, name, songIds: ids }, { onSuccess: () => { setDoing(null); added(name) } })} />
      )}
    </SongMenuContext.Provider>
  )
}

/** The three dots. Pass `quiet` where the row's own keyboard menu does the same. */
export function MenuButton({ quiet = false, className, label, ...what }: MenuFor & { label: string; quiet?: boolean; className?: string }) {
  const show = useSongMenu()
  return (
    <Button
      variant="ghost"
      size="icon-xs"
      aria-label={`Options for ${label}`}
      aria-haspopup="menu"
      tabIndex={quiet ? -1 : undefined}
      onClick={(event) => {
        event.stopPropagation()
        const { left, bottom } = event.currentTarget.getBoundingClientRect()
        show(what, { clientX: left, clientY: bottom })
      }}
      className={className}
    >
      <DotsThreeVertical weight="bold" />
    </Button>
  )
}
