import { useMemo, useState, type KeyboardEvent } from 'react'
import type { Playlist, Song } from '../../api/client'
import { usePlaylistActions, usePlaylists, useSongs } from '../../api/queries'
import { Button } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { FolderPicker } from '../../components/FolderPicker'
import { Empty, Loading } from '../../components/Page'
import { Where } from '../../components/Where'
import { length, number, songs as songCount } from '../../lib/format'
import { go } from '../../lib/route'
import { ToCheck } from './ToCheck'

export function PlaylistsPage() {
  const playlists = usePlaylists()
  const songs = useSongs().data
  const { save } = usePlaylistActions()
  const [picked, setPicked] = useState<string | null>(null)
  const [naming, setNaming] = useState(false)
  const byId = useMemo(() => new Map(songs?.map((song) => [song.id, song])), [songs])
  const chosen = playlists.data?.find((playlist) => playlist.id === picked) ?? playlists.data?.[0]

  if (playlists.error) return <Frame><Empty title="Your playlists couldn’t be loaded">{playlists.error.message}</Empty></Frame>
  if (!playlists.data || !songs) return <Frame><Loading>Loading playlists</Loading></Frame>
  const create = <Button onClick={() => setNaming(true)}>New playlist</Button>
  return (
    <Frame>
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
        <Empty title="No playlists yet" action={<div className="flex gap-3">{create}<Button quiet onClick={() => go('claude')}>Connect Claude</Button></div>}>
          Make one here, or ask Claude to copy one from Spotify using songs you have. They’re copied to the iPod when it’s connected.
        </Empty>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-[16rem_minmax(0,1fr)]">
          <div className="flex min-h-0 flex-col border-r border-line">
            <nav aria-label="Playlists" className="scroll-area min-h-0 flex-1 py-2">
              {playlists.data.map((playlist) => (
                <button
                  key={playlist.id}
                  type="button"
                  aria-current={playlist.id === chosen.id}
                  onClick={() => setPicked(playlist.id)}
                  className={`flex w-full items-baseline justify-between gap-3 px-4 py-1.5 text-left -outline-offset-2 ${playlist.id === chosen.id ? 'bg-lit-dim font-semibold' : 'hover:bg-face-alt'}`}
                >
                  <span className="truncate" title={playlist.name}>{playlist.name}</span>
                  <span className="text-sm font-normal text-ink-soft">{number(playlist.songs.length)}</span>
                </button>
              ))}
            </nav>
            <div className="border-t border-line p-3">{create}</div>
          </div>
          <Editor key={chosen.id} playlist={chosen} songs={byId} />
        </div>
      )}
    </Frame>
  )
}

function Frame({ children }: { children: React.ReactNode }) {
  return <main className="mx-3 flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg bg-face">{children}</main>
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
  const [open, setOpen] = useState<'rename' | 'delete' | 'export' | null>(null)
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
      <header className="flex items-start justify-between gap-6 px-6 pt-5 pb-3">
        <div className="min-w-0">
          <h1 className="wide truncate text-xl leading-tight font-semibold" title={playlist.name}>{playlist.name}</h1>
          <p className="mt-1 text-ink-soft">
            {songCount(rows.length)}{total > 0 && `, ${length(total)}`}. {playlist.from_spotify && 'Copied from Spotify. '}{playlist.on_ipod ? 'On the iPod.' : 'Not on the iPod yet.'}
          </p>
        </div>
        <div className="flex shrink-0 gap-2">
          <Button quiet onClick={() => setOpen('rename')}>Rename</Button>
          <Button quiet onClick={() => setOpen('export')}>Export</Button>
          <Button quiet onClick={() => setOpen('delete')}>Delete</Button>
        </div>
      </header>
      {playlist.unmatched.length > 0 && <ToCheck playlist={playlist} songs={songs} />}
      {rows.length === 0 ? (
        <Empty title="This playlist is empty" action={<Button quiet onClick={() => go('library')}>Choose songs</Button>}>
          Choose songs in your library, then pick this playlist from “Add to playlist”.
        </Empty>
      ) : (
        <ol
          role="listbox"
          aria-label={`Songs in ${playlist.name}. Hold Alt and press the arrow keys to move one, or Delete to take it out.`}
          aria-activedescendant={`playlist-row-${active}`}
          tabIndex={0}
          onKeyDown={onKeyDown}
          className="narrow scroll-area group min-h-0 flex-1 border-t border-line outline-none"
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
                className={`grid h-[34px] grid-cols-[2.25rem_minmax(0,5fr)_minmax(0,4fr)_minmax(0,4fr)_3.5rem_1.75rem_2rem] items-center gap-x-3 px-5 [content-visibility:auto] ${index === active ? 'bg-lit-dim group-focus-visible:bg-lit group-focus-visible:text-lit-ink' : 'hover:bg-face-alt'} ${dragged === index ? 'opacity-40' : ''}`}
              >
                <span className="text-right opacity-70">{index + 1}</span>
                <span className="truncate" title={row.title}>{row.title}</span>
                <span className="truncate">{row.artist}</span>
                <span className="truncate opacity-70">{song ? song.album : 'No longer in your library'}</span>
                <span className="text-right opacity-70">{song && length(song.duration_ms)}</span>
                {song ? <Where song={song} /> : <span />}
                <button type="button" tabIndex={-1} aria-label={`Take out ${row.title}`} title="Take out" onClick={(event) => { event.stopPropagation(); drop(index) }} className="rounded px-1.5 opacity-60 hover:opacity-100">✕</button>
              </li>
            )
          })}
        </ol>
      )}
      {draft && (
        <footer className="flex items-center gap-3 border-t border-line bg-face-alt px-6 py-3">
          <p role={save.error ? 'alert' : 'status'} className={`mr-auto ${save.error ? 'text-hold' : ''}`}>
            {save.error?.message ?? 'You’ve changed this playlist. Saving also updates the iPod.'}
          </p>
          <Button quiet onClick={() => setDraft(null)}>Discard</Button>
          <Button disabled={save.isPending} onClick={() => save.mutate({ id: playlist.id, name: playlist.name, songIds: rows.map((row) => row.songId) })}>Save playlist</Button>
        </footer>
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
          {remove.error && <p role="alert" className="mt-3 text-hold">{remove.error.message}</p>}
          <div className="mt-6 flex justify-end gap-3">
            <Button quiet onClick={() => setOpen(null)}>Keep it</Button>
            <Button disabled={remove.isPending} onClick={() => remove.mutate(playlist.id, { onSuccess: () => setOpen(null) })}>Delete playlist</Button>
          </div>
        </Dialog>
      )}
      {open === 'export' && (
        <Dialog title={`Export ${playlist.name}`} onClose={() => setOpen(null)}>
          <p className="mt-3 mb-4">Saves an M3U8 file that other players can open. It points to the songs in your library, so keep both on the same drive.</p>
          <FolderPicker label="Choose folder and export" name="Export folder" busy={exportTo.isPending} error={exportTo.error} onChoose={(folder) => exportTo.mutate({ id: playlist.id, folder })} />
          {exportTo.data && <p role="status" className="mt-3 break-all select-text">Exported to {exportTo.data.path}</p>}
          <div className="mt-6 flex justify-end"><Button quiet onClick={() => setOpen(null)}>Close</Button></div>
        </Dialog>
      )}
    </section>
  )
}

export function NameDialog({ title, action, start = '', error, onClose, onSave }: {
  title: string
  action: string
  start?: string
  error: Error | null
  onClose: () => void
  onSave: (name: string) => void
}) {
  const [name, setName] = useState(start)
  return (
    <Dialog title={title} onClose={onClose}>
      <form className="mt-4" onSubmit={(event) => { event.preventDefault(); onSave(name) }}>
        <label className="block">
          <span className="text-sm text-ink-soft">Name</span>
          {/* eslint-disable-next-line jsx-a11y/no-autofocus -- the dialog exists to ask for this */}
          <input autoFocus value={name} maxLength={200} onChange={(event) => setName(event.target.value)} className="mt-0.5 w-full rounded-md border border-edge bg-face px-2.5 py-1.5 select-text" />
        </label>
        {error && <p role="alert" className="mt-3 text-hold">{error.message}</p>}
        <div className="mt-6 flex justify-end gap-3">
          <Button quiet onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={!name.trim() || name.trim() === start}>{action}</Button>
        </div>
      </form>
    </Dialog>
  )
}
