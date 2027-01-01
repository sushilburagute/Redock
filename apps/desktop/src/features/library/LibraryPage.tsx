import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { useSongs, useStatus } from '../../api/queries'
import { ColumnList } from '../../components/ColumnList'
import { Cover } from '../../components/Cover'
import { Empty, Loading } from '../../components/Page'
import { SongTable } from '../../components/SongTable'
import { Button } from '../../components/Button'
import { AddToPlaylist } from '../playlists/AddToPlaylist'
import { TagEditor } from '../changes/TagEditor'
import type { Song } from '../../api/client'
import { songs as songCount } from '../../lib/format'
import { filterSongs, groupAlbums, groupArtists, SHOW_LABELS, type Show } from '../../lib/songs'

export function LibraryPage() {
  const all = useSongs()
  const scanning = useStatus().data?.jobs.some((job) => job.kind === 'scan')
  const [query, setQuery] = useState('')
  const [show, setShow] = useState<Show>('all')
  const [artist, setArtist] = useState<string | null>(null)
  const [album, setAlbum] = useState<string | null>(null)
  const [picked, setPicked] = useState<Song[]>([])
  const [editing, setEditing] = useState<Song[] | null>(null)
  const search = useRef<HTMLInputElement>(null)
  const typed = useDeferredValue(query)

  useEffect(() => {
    const focusSearch = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'f') {
        event.preventDefault()
        search.current?.select()
      }
    }
    window.addEventListener('keydown', focusSearch)
    return () => window.removeEventListener('keydown', focusSearch)
  }, [])

  const found = useMemo(() => filterSongs(all.data ?? [], typed, show), [all.data, typed, show])
  const artists = useMemo(() => groupArtists(found), [found])
  // A choice that the search has hidden counts as no choice, and comes back with it.
  const chosenArtist = artists.find((group) => group.key === artist)
  const byArtist = chosenArtist?.songs ?? found
  const albums = useMemo(() => groupAlbums(byArtist), [byArtist])
  const chosenAlbum = albums.find((group) => group.key === album)
  const shown = chosenAlbum?.songs ?? byArtist

  const ids = new Set(shown.map((song) => song.id))
  const editable = picked.filter((song) => ids.has(song.id) && !song.problem)

  if (all.error) return <Frame><Empty title="Your songs couldn’t be loaded">{all.error.message}</Empty></Frame>
  if (!all.data) return <Frame><Loading>Loading your songs</Loading></Frame>
  if (all.data.length === 0) {
    return (
      <Frame>
        {scanning ? <Loading>Reading your music folder. Songs appear here as soon as it’s done.</Loading> : (
          <Empty title="No songs in this folder">Redock looks for MP3, M4A and FLAC files. Add some, then choose “Scan again” below.</Empty>
        )}
      </Frame>
    )
  }

  return (
    <Frame>
      <div className="flex items-center gap-3 border-b border-line px-4 py-2.5">
        <input
          ref={search}
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => event.key === 'Escape' && setQuery('')}
          placeholder="Search title, artist or album"
          aria-label="Search songs"
          className="w-80 rounded-md border border-edge bg-face px-3 py-1.5 select-text placeholder:text-ink-soft"
        />
        <select
          value={show}
          onChange={(event) => setShow(event.target.value as Show)}
          aria-label="Which songs to show"
          className={`rounded-md border bg-face px-2.5 py-1.5 ${show === 'all' ? 'border-edge' : 'border-lit font-semibold'}`}
        >
          {Object.entries(SHOW_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <p role="status" className="ml-auto text-ink-soft">{songCount(shown.length)}</p>
        {shown.length > 0 && <AddToPlaylist songs={editable} />}
        {shown.length > 0 && (
          <Button quiet disabled={!editable.length} onClick={() => setEditing(editable)}>
            {editable.length > 1 ? `Edit ${songCount(editable.length)}` : 'Edit tags'}
          </Button>
        )}
      </div>
      {editing && <TagEditor songs={editing} onClose={() => setEditing(null)} />}
      {found.length === 0 ? (
        <Empty title="Nothing matches" action={<Button quiet onClick={() => { setQuery(''); setShow('all') }}>Show all songs</Button>}>
          {query ? 'Try fewer words, or part of a name.' : `No songs are in “${SHOW_LABELS[show]}”.`}
        </Empty>
      ) : (
        <div className="grid min-h-0 flex-1 grid-cols-[13rem_16rem_minmax(0,1fr)] max-[1020px]:grid-cols-[14rem_minmax(0,1fr)]">
          <div className="contents max-[1020px]:hidden">
            <ColumnList label="Artists" all="All artists" groups={artists} value={chosenArtist?.key ?? null} onChange={(key) => { setArtist(key); setAlbum(null) }} />
          </div>
          <ColumnList label="Albums" all="All albums" groups={albums} value={chosenAlbum?.key ?? null} onChange={setAlbum} covers />
          <div className="flex min-h-0 flex-col">
            {chosenAlbum && (
              <header className="flex items-end gap-4 px-5 pt-4 pb-3">
                <Cover song={chosenAlbum.songs.find((song) => song.has_artwork && song.in_library)} size={112} />
                <div className="min-w-0 pb-1">
                  <h1 className="wide line-clamp-2 text-xl leading-tight font-semibold">{chosenAlbum.name || 'No album'}</h1>
                  <p className="truncate">{chosenAlbum.detail}</p>
                  <p className="text-sm text-ink-soft">
                    {[chosenAlbum.songs.find((song) => song.year)?.year, songCount(chosenAlbum.songs.length)].filter(Boolean).join(', ')}
                  </p>
                </div>
              </header>
            )}
            <SongTable songs={shown} label={chosenAlbum ? `Songs on ${chosenAlbum.name}` : 'Songs'} inAlbum={Boolean(chosenAlbum)} onSelect={setPicked} />
          </div>
        </div>
      )}
    </Frame>
  )
}

function Frame({ children }: { children: React.ReactNode }) {
  return <main className="mx-3 flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg bg-face">{children}</main>
}
