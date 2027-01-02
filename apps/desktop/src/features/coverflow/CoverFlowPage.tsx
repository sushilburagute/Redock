import { ListBullets, MagnifyingGlass, X } from '@phosphor-icons/react'
import { useDeferredValue, useMemo, useState } from 'react'
import { lost, useSongs, useStatus } from '../../api/queries'
import { Empty, Failed, Loading, Page, Pane, Toolbar } from '../../components/Page'
import { Button } from '../../components/ui/button'
import { Input } from '../../components/ui/input'
import { Select } from '../../components/ui/select'
import { number } from '../../lib/format'
import { go } from '../../lib/route'
import { filterSongs, groupAlbums, groupArtists } from '../../lib/songs'
import { CoverFlow } from './CoverFlow'

type Order = 'artist' | 'album'
const ORDERS = [['artist', 'By artist'], ['album', 'By album']] as const

/** The whole library as covers, the way the iPod shows it. */
export function CoverFlowPage() {
  const all = useSongs()
  const scanning = useStatus().data?.jobs.some((job) => job.kind === 'scan')
  const [query, setQuery] = useState('')
  const [order, setOrder] = useState<Order>('artist')
  const typed = useDeferredValue(query)
  const albums = useMemo(() => {
    const songs = filterSongs(all.data ?? [], typed, 'all').filter((song) => song.kind === 'music' && !song.problem)
    return order === 'album' ? groupAlbums(songs) : groupArtists(songs).flatMap((artist) => groupAlbums(artist.songs))
  }, [all.data, typed, order])

  if (lost(all).length) return <Page title="Cover Flow"><Failed title="Your songs couldn’t be loaded" of={[all]} /></Page>
  if (!all.data) return <Page title="Cover Flow"><Loading>Loading your albums</Loading></Page>
  if (!all.data.length) {
    return (
      <Page title="Cover Flow">
        {scanning ? <Loading>Reading your music folder. Albums appear here as soon as it’s done.</Loading> : <Empty title="No albums yet">Redock looks for MP3, M4A and FLAC files. Add some to your music folder, then choose “Scan again” below.</Empty>}
      </Page>
    )
  }
  return (
    <Pane>
      <Toolbar>
        <h1 className="type-title text-fg">Cover Flow</h1>
        <p role="status" className="mr-auto pl-1 type-meta text-fg-tertiary">{number(albums.length)} {albums.length === 1 ? 'album' : 'albums'}</p>
        <div className="relative w-56">
          <MagnifyingGlass className="pointer-events-none absolute top-[7px] left-2 text-fg-tertiary" />
          <Input type="search" aria-label="Search albums" placeholder="Search" value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => event.key === 'Escape' && setQuery('')} className="w-full pr-7 pl-7" />
          {query && <Button variant="ghost" size="icon-xs" aria-label="Clear the search" onClick={() => setQuery('')} className="absolute top-1 right-1"><X size={12} weight="bold" /></Button>}
        </div>
        <Select label="Order of albums" value={order} options={ORDERS} onChange={setOrder} />
        <Button variant="secondary" onClick={() => go('library')}><ListBullets size={14} />See as a list</Button>
      </Toolbar>
      {albums.length ? <CoverFlow key={order} albums={albums} /> : (
        <Empty title="No albums match" action={<Button variant="secondary" onClick={() => setQuery('')}>Show all albums</Button>}>Try fewer words, or part of a name.</Empty>
      )}
    </Pane>
  )
}
