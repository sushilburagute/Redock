import { MusicNotesPlus, Playlist as PlaylistIcon, Plus, X } from '@phosphor-icons/react'
import { useMemo, useState, type KeyboardEvent } from 'react'
import type { Playlist, Song } from '../../api/client'
import { lost, usePlaylistActions, usePlaylists, useSongs } from '../../api/queries'
import { Button } from '../../components/ui/button'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { FolderPicker } from '../../components/FolderPicker'
import { ActionBar, Empty, Failed, Loading, Page, Pane, Toolbar } from '../../components/Page'
import { cn } from '../../lib/cn'
import { Where } from '../../components/Where'
import { length, number, songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'
import { AddSongs } from './AddSongs'
import { NameDialog } from './NameDialog'
import { ImportPlaylist } from './ImportPlaylist'
import { ToCheck } from './ToCheck'

export function PlaylistsPage() {
  const playlists = usePlaylists()
  const allSongs = useSongs()
  const songs = allSongs.data
  const { save } = usePlaylistActions()
  const [picked, setPicked] = useState<string | null>(null)
  /** Just imported. It gets its number once it's saved. */
  const [madeName, setMadeName] = useState<string | null>(null)
  const [naming, setNaming] = useState(false)
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const chosen = playlists.data?.find((playlist) => playlist.id === picked) ?? playlists.data?.find((playlist) => playlist.name === madeName) ?? playlists.data?.[0]

  const missing = lost(playlists, allSongs)
  if (missing.length) return <Page title="Playlists"><Failed title="Your playlists couldn’t be loaded" of={missing} /></Page>
  if (!playlists.data || !songs) return <Pane><div className="grid min-h-0 flex-1 grid-cols-[14rem_minmax(0,1fr)]"><div className="border-r border-line-subtle" /><div className="flex flex-col"><Toolbar>{null}</Toolbar><Loading>Loading playlists</Loading></div></div></Pane>
  const create = <Button variant={chosen ? 'secondary' : 'primary'} className={chosen && 'flex-1 px-2'} onClick={() => setNaming(true)}><Plus size={14} />New playlist</Button>
  const bringIn = <ImportPlaylist onDone={(name) => { setPicked(null); setMadeName(name) }} />
  return (
    <Pane>
      {naming && (
        <NameDialog
          title="New playlist"
          action="Make playlist"
          error={save.error}
          onClose={() => setNaming(false)}
          onSave={(name) => save.mutate({ id: null, name, songIds: [] }, { onSuccess: () => setNaming(false) })}
        />
      )}
      {!chosen ? (
        <>
        <Toolbar><h1 className="type-title text-fg">Playlists</h1></Toolbar>
        <Empty icon={PlaylistIcon} title="No playlists yet" action={<div className="flex gap-2">{create}{bringIn}<Button variant="secondary" onClick={() => go('claude')}>Connect an assistant</Button></div>}>
          Make one here, import a playlist file, or ask an assistant to copy one from Spotify using songs you have. They’re copied to the iPod when it’s connected.
        </Empty>
        </>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-[14rem_minmax(0,1fr)]">
          <div className="flex min-h-0 flex-col border-r border-line-subtle">
            <nav aria-label="Playlists" className="scroll-area min-h-0 flex-1 space-y-px p-1.5">
              {playlists.data.map((playlist) => (
                <button
                  key={playlist.id}
                  type="button"
                  aria-current={playlist.id === chosen.id}
                  onClick={() => setPicked(playlist.id)}
                  className={cn('group flex h-[30px] w-full items-center gap-2 rounded-md px-2.5 text-left type-ui -outline-offset-2 transition-colors ease-out', playlist.id === chosen.id ? 'bg-surface-3 text-fg' : 'hover:bg-surface-2 hover:text-fg')}
                >
                  <PlaylistIcon weight={playlist.id === chosen.id ? 'fill' : 'regular'} className={cn('shrink-0', playlist.id !== chosen.id && 'text-fg-tertiary group-hover:text-fg')} />
                  <span className="flex-1 truncate" title={playlist.name}>{playlist.name}</span>
                  <span className="type-meta text-fg-tertiary">{number(playlist.songs.length)}</span>
                </button>
              ))}
            </nav>
            <div className="border-t border-line-subtle p-2"><div className="flex gap-1.5">{create}{bringIn}</div></div>
          </div>
          <Editor key={chosen.id} playlist={chosen} songs={byId} />
        </div>
      )}
    </Pane>
  )
}

interface Row {
  key: string
  songId: string
  title: string
  artist: string
}

const rowsOf = (playlist: Playlist): Row[] =>
  playlist.songs.map((song, index) => ({ key: `${song.song_id}-${index}`, songId: song.song_id, title: song.title, artist: song.artist }))

/** Changes stay here until they're saved. Saving applies them, and Changes can undo it. */
function Editor({ playlist, songs }: { playlist: Playlist; songs: Map<string, Song> }) {
  const { save, remove, exportTo } = usePlaylistActions()
  const [edited, setEdited] = useState<{ of: string; rows: Row[] } | null>(null)
  const [active, setActive] = useState(0)
  const [dragged, setDragged] = useState<number | null>(null)
  const [open, setOpen] = useState<'add' | 'rename' | 'delete' | 'export' | null>(null)
  const saved = useMemo(() => rowsOf(playlist), [playlist])
  const version = saved.map((row) => row.songId).join()
  // An edit belongs to the version it was made on. Once that is saved, it has done its job.
  const draft = edited?.of === version ? edited.rows : null
  const setDraft = (next: Row[] | null) => setEdited(next && { of: version, rows: next })
  const rows = draft ?? saved
  const total = rows.reduce((sum, row) => sum + (songs.get(row.songId)?.duration_ms ?? 0), 0)

  const move = (from: number, to: number) => {
    if (to < 0 || to >= rows.length || from === to) return
    const next = [...rows]
    const [row] = next.splice(from, 1)
    if (row) next.splice(to, 0, row)
    setDraft(next)
    setActive(to)
  }
  const drop = (index: number) => {
    setDraft(rows.filter((_, i) => i !== index))
    setActive(Math.max(0, Math.min(index, rows.length - 2)))
  }
  const onKeyDown = (event: KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key]
    if (step) {
      event.preventDefault()
      if (event.altKey) move(active, active + step)
      else setActive(Math.max(0, Math.min(rows.length - 1, active + step)))
    } else if (event.key === 'Delete' && rows[active]) {
      event.preventDefault()
      drop(active)
    }
  }

  return (
    <section aria-label={playlist.name} className="flex min-h-0 flex-col">
      <Toolbar>
        <h1 className="truncate type-title text-fg" title={playlist.name}>{playlist.name}</h1>
          <p className="min-w-0 flex-1 truncate pl-1 type-meta text-fg-tertiary">
            {songCount(rows.length)}{total > 0 && `, ${length(total)}`}. {playlist.from_spotify && 'Copied from Spotify. '}{playlist.on_ipod ? 'On the iPod.' : 'Not on the iPod yet.'}
          </p>
        <div className="flex shrink-0 gap-1">
          <Button variant="secondary" size="sm" onClick={() => setOpen('add')}><Plus size={12} weight="bold" />Add songs</Button>
          <Button variant="ghost" size="sm" onClick={() => setOpen('rename')}>Rename</Button>
          <Button variant="ghost" size="sm" onClick={() => setOpen('export')}>Export</Button>
          <Button variant="ghost" size="sm" onClick={() => setOpen('delete')}>Delete</Button>
        </div>
      </Toolbar>
      {playlist.unmatched.length > 0 && <ToCheck playlist={playlist} songs={songs} />}
      {rows.length === 0 ? (
        <Empty small icon={MusicNotesPlus} title="This playlist is empty" action={<Button onClick={() => setOpen('add')}><MusicNotesPlus size={14} />Choose songs</Button>}>
          Tick as many songs as you like, and add them together.
        </Empty>
      ) : (
        <ol
          role="listbox"
          aria-label={`Songs in ${playlist.name}. Hold Alt and press the arrow keys to move one, or Delete to take it out.`}
          aria-activedescendant={`playlist-row-${active}`}
          tabIndex={0}
          onKeyDown={onKeyDown}
          className="scroll-area group min-h-0 flex-1 p-1.5 outline-none"
        >
          {rows.map((row, index) => {
            const song = songs.get(row.songId)
            return (
              // eslint-disable-next-line jsx-a11y/click-events-have-key-events -- keys are handled by the list
              <li
                key={row.key}
                id={`playlist-row-${index}`}
                role="option"
                aria-selected={index === active}
                draggable
                onClick={() => setActive(index)}
                onDragStart={() => setDragged(index)}
                onDragOver={(event) => event.preventDefault()}
                onDrop={() => { if (dragged !== null) move(dragged, index); setDragged(null) }}
                onDragEnd={() => setDragged(null)}
                className={cn('group/row grid h-8 grid-cols-[1.75rem_minmax(0,5fr)_minmax(0,4fr)_minmax(0,4fr)_3.25rem_0.875rem_1.5rem] items-center gap-x-3 rounded-md px-2.5 [content-visibility:auto]', index === active ? 'bg-surface-3 group-focus-visible:bg-brand-muted' : 'hover:bg-surface-2', dragged === index && 'opacity-40')}
              >
                <span className="text-right type-meta text-fg-tertiary">{index + 1}</span>
                <span className="truncate type-ui text-fg" title={row.title}>{row.title}</span>
                <span className="truncate">{row.artist}</span>
                <span className="truncate text-fg-tertiary">{song ? song.album : 'No longer in your library'}</span>
                <span className="text-right type-meta text-fg-tertiary">{song && length(song.duration_ms)}</span>
                {song ? <Where song={song} /> : <span />}
                <Button variant="ghost" size="icon-xs" tabIndex={-1} aria-label={`Take out ${row.title}`} title="Take out" onClick={(event) => { event.stopPropagation(); drop(index) }} className={cn('hover:bg-surface-4', index !== active && 'opacity-0 group-hover/row:opacity-100')}><X size={12} weight="bold" /></Button>
              </li>
            )
          })}
        </ol>
      )}
      {draft && (
        <ActionBar>
          <p role={save.error ? 'alert' : 'status'} className={cn('mr-auto type-body', save.error && 'text-danger')}>
            {save.error?.message ?? 'You’ve changed this playlist. Saving also updates the iPod.'}
          </p>
          <Button variant="secondary" onClick={() => setDraft(null)}>Discard</Button>
          <Button disabled={save.isPending} onClick={() => save.mutate({ id: playlist.id, name: playlist.name, songIds: rows.map((row) => row.songId) })}>Save playlist</Button>
        </ActionBar>
      )}

      {open === 'add' && (
        <AddSongs
          to={playlist.name}
          already={new Set(rows.map((row) => row.songId))}
          onClose={() => setOpen(null)}
          onAdd={(added) => {
            setDraft([...rows, ...added.map((song) => ({ key: `new-${song.id}`, songId: song.id, title: song.title, artist: song.artist }))])
            setOpen(null)
          }}
        />
      )}
      {open === 'rename' && (
        <NameDialog
          title={`Rename ${playlist.name}`}
          action="Rename"
          start={playlist.name}
          error={save.error}
          onClose={() => setOpen(null)}
          onSave={(name) => save.mutate({ id: playlist.id, name, songIds: rows.map((row) => row.songId) }, { onSuccess: () => setOpen(null) })}
        />
      )}
      {open === 'delete' && (
        <Dialog title={`Delete ${playlist.name}?`} onClose={() => setOpen(null)}>
          <p className="mt-3">It’s removed here and from the iPod. The songs themselves stay. You can undo this in Changes.</p>
          {remove.error && <p role="alert" className="mt-3 text-danger">{remove.error.message}</p>}
          <DialogActions>
            <Button variant="secondary" onClick={() => setOpen(null)}>Keep it</Button>
            <Button variant="danger" disabled={remove.isPending} onClick={() => remove.mutate(playlist.id, { onSuccess: () => setOpen(null) })}>Delete playlist</Button>
          </DialogActions>
        </Dialog>
      )}
      {open === 'export' && (
        <Dialog title={`Export ${playlist.name}`} onClose={() => setOpen(null)}>
          <p className="mt-3 mb-4">Saves an M3U8 file that other players can open. It points to the songs in your library, so keep both on the same drive.</p>
          <FolderPicker label="Choose folder and export" name="Export folder" busy={exportTo.isPending} error={exportTo.error} onChoose={(folder) => exportTo.mutate({ id: playlist.id, folder })} />
          {exportTo.data && <p role="status" className="mt-3 break-all select-text">Exported to {exportTo.data.path}</p>}
          <DialogActions><Button variant="secondary" onClick={() => setOpen(null)}>Close</Button></DialogActions>
        </Dialog>
      )}
    </section>
  )
}
