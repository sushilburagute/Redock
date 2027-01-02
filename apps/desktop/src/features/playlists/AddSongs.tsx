import { MagnifyingGlass } from '@phosphor-icons/react'
import { useDeferredValue, useMemo, useState } from 'react'
import type { Song } from '../../api/client'
import { useSongs } from '../../api/queries'
import { Empty } from '../../components/Page'
import { SongTable } from '../../components/SongTable'
import { Button } from '../../components/ui/button'
import { Dialog, DialogActions } from '../../components/ui/dialog'
import { Input } from '../../components/ui/input'
import { songs as songCount } from '../../lib/format'
import { filterSongs } from '../../lib/songs'

/** Ticks as many songs as wanted, over several searches, and adds them in one go. */
export function AddSongs({ to, already, onClose, onAdd }: { to: string; already: ReadonlySet<string>; onClose: () => void; onAdd: (songs: Song[]) => void }) {
  const all = useSongs().data
  const [query, setQuery] = useState('')
  const [chosen, setChosen] = useState<Song[]>([])
  const typed = useDeferredValue(query)
  const shown = useMemo(() => filterSongs(all ?? [], typed, 'all').filter((song) => song.kind === 'music' && !song.problem && !already.has(song.id)), [all, typed, already])
  return (
    <Dialog wide title={`Add songs to ${to}`} onClose={onClose}>
      <div className="relative mt-3">
        <MagnifyingGlass className="pointer-events-none absolute top-[7px] left-2 text-fg-tertiary" />
        {/* eslint-disable-next-line jsx-a11y/no-autofocus -- searching is the first step here */}
        <Input autoFocus type="search" aria-label="Search songs to add" placeholder="Search title, artist or album" value={query} onChange={(event) => setQuery(event.target.value)} className="w-full pl-7" />
      </div>
      <div className="mt-3 flex h-[min(26rem,55vh)] flex-col overflow-hidden rounded-md border border-line bg-surface-1">
        {shown.length || chosen.length ? <SongTable adding songs={shown} label="Songs to add" onSelect={setChosen} /> : <Empty small icon={MagnifyingGlass} title="No songs match">Songs already in the playlist aren’t listed.</Empty>}
      </div>
      <DialogActions>
        <p role="status" className="mr-auto type-meta text-fg-tertiary">{chosen.length ? `${songCount(chosen.length)} ticked` : 'Tick songs, or hold Shift to tick several in a row.'}</p>
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button disabled={!chosen.length} onClick={() => onAdd(chosen)}>Add {songCount(chosen.length)}</Button>
      </DialogActions>
    </Dialog>
  )
}
