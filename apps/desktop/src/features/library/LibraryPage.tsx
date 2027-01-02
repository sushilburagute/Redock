import { ClockClockwise, MagnifyingGlass, MusicNotes, PencilSimple, SquareSplitHorizontal, User, VinylRecord, X, type Icon } from '@phosphor-icons/react'
import { useDeferredValue, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { Song } from '../../api/client'
import { lost, useSongs, useStatus } from '../../api/queries'
import { Empty, Failed, Loading, Page, Pane, Toolbar } from '../../components/Page'
import { Tabs } from '../../components/Tabs'
import { Button } from '../../components/ui/button'
import { Input } from '../../components/ui/input'
import { Kbd } from '../../components/ui/kbd'
import { Select } from '../../components/ui/select'
import { cn } from '../../lib/cn'
import { songs as songCount } from '../../lib/format'
import { setPlace, usePlace, type View } from '../../lib/libraryView'
import { filterSongs, SHOW_LABELS, type Show } from '../../lib/songs'
import { TagEditor } from '../changes/TagEditor'
import { AddToPlaylist } from '../playlists/AddToPlaylist'
import { Albums, Artists, Browse, NewlyAdded, Songs } from './views'
import { system } from '../../lib/system'

const SHOWS = Object.entries(SHOW_LABELS) as [Show, string][]
const VIEWS: { id: View; label: string; icon: Icon; show: (props: { songs: Song[]; onSelect: (songs: Song[]) => void }) => ReactNode }[] = [
  { id: 'browse', label: 'Browse', icon: SquareSplitHorizontal, show: Browse },
  { id: 'songs', label: 'Songs', icon: MusicNotes, show: Songs },
  { id: 'albums', label: 'Albums', icon: VinylRecord, show: Albums },
  { id: 'artists', label: 'Artists', icon: User, show: Artists },
  { id: 'new', label: 'Newly added', icon: ClockClockwise, show: NewlyAdded },
]

export function LibraryPage() {
  const all = useSongs()
  const place = usePlace()
  const scanning = useStatus().data?.jobs.some((job) => job.kind === 'scan')
  const [query, setQuery] = useState('')
  const [show, setShow] = useState<Show>('all')
  const [ticked, setTicked] = useState<{ in: string; songs: Song[] }>({ in: '', songs: [] })
  const [clears, setClears] = useState(0)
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
  const ids = useMemo(() => new Set(found.map((song) => song.id)), [found])
  // Each list keeps its own ticks, so going to another one starts afresh.
  const here = [place.view, place.artist, place.album, clears].join('|')
  const chosen = ticked.in === here ? ticked.songs.filter((song) => ids.has(song.id)) : []
  const editable = chosen.filter((song) => !song.problem)

  if (lost(all).length) return <Page title="Library"><Failed title="Your songs couldn’t be loaded" of={[all]} /></Page>
  if (!all.data) return <Page title="Library"><Loading>Loading your songs</Loading></Page>
  if (all.data.length === 0) {
    return (
      <Page title="Library">
        {scanning ? <Loading>Reading your music folder. Songs appear here as soon as it’s done.</Loading> : (
          <Empty title="No songs in this folder">Redock looks for MP3, M4A and FLAC files. Add some, then choose “Scan again” below.</Empty>
        )}
      </Page>
    )
  }

  const Current = VIEWS.find((view) => view.id === place.view)?.show ?? Browse
  return (
    <Pane>
      <Toolbar>
        <div className="relative w-72 min-w-32">
          <MagnifyingGlass className="pointer-events-none absolute top-[7px] left-2 text-fg-tertiary" />
          <Input
            ref={search}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => event.key === 'Escape' && setQuery('')}
            placeholder="Search title, artist or album"
            aria-label="Search songs"
            className="peer w-full pr-14 pl-7"
          />
          {!query && <span className="pointer-events-none absolute top-[6px] right-1.5 hidden peer-focus:hidden @min-[54rem]:block"><Kbd>{system.key('F')}</Kbd></span>}
          {query && <Button variant="ghost" size="icon-xs" aria-label="Clear the search" onClick={() => { setQuery(''); search.current?.focus() }} className="absolute top-1 right-1"><X size={12} weight="bold" /></Button>}
        </div>
        <Select label="Which songs to show" value={show} options={SHOWS} onChange={setShow} className={cn(show !== 'all' && 'border-brand-border bg-brand-muted')} />
        <p role="status" className="ml-auto shrink-0 pr-1 type-meta text-fg-tertiary">{chosen.length ? `${songCount(chosen.length)} ticked` : songCount(found.length)}</p>
        {chosen.length > 0 && (
          <>
            <Button variant="ghost" size="sm" onClick={() => setClears(clears + 1)}>Clear</Button>
            <AddToPlaylist songs={editable} />
            <Button variant="secondary" disabled={!editable.length} onClick={() => setEditing(editable)}>
              <PencilSimple size={14} />{editable.length > 1 ? `Edit ${songCount(editable.length)}` : 'Edit tags'}
            </Button>
          </>
        )}
      </Toolbar>
      {editing && <TagEditor songs={editing} onClose={() => setEditing(null)} />}
      <Tabs<View> label="Ways to see your library" value={place.view} onChange={(view) => setPlace({ view, album: null })} tabs={VIEWS}>
        {found.length === 0 ? (
          <Empty title="Nothing matches" action={<Button variant="secondary" onClick={() => { setQuery(''); setShow('all') }}>Show all songs</Button>}>
            {query ? 'Try fewer words, or part of a name.' : `No songs are in “${SHOW_LABELS[show]}”.`}
          </Empty>
        ) : <Current key={`${place.view}-${clears}`} songs={found} onSelect={(songs) => setTicked({ in: here, songs })} />}
      </Tabs>
    </Pane>
  )
}
